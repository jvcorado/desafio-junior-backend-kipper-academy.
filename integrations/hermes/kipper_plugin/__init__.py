"""Guided WhatsApp intake for the routed Kipper group."""
import asyncio
import hashlib
import http.client
import json
import re
import sqlite3
import unicodedata
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

PROFILE = Path('/opt/data/profiles/kipper-triagem')
STATE = PROFILE / 'kipper-support.sqlite'
SECRET = PROFILE / 'kipper-ingress.json'
SESSION_DIRS = (Path('/opt/data/platforms/whatsapp/session'), Path('/opt/data/whatsapp/session'))
DEFAULT_ORDER = {'BILLING': 0, 'TECHNICAL': 1, 'OTHER': 2}
MAIN_MENU = 'Como posso ajudar?\n1. Ver status dos meus chamados\n2. Novo chamado\n3. Encerrar todos os meus chamados'
STATUS = {'RECEIVED': 'Recebido', 'PROCESSING': 'Em análise', 'REVIEW': 'Em revisão', 'READY': 'Aguardando envio',
          'SENDING': 'Em encaminhamento', 'FORWARDED': 'Encaminhado', 'DELIVERY_FAILED': 'Falha no encaminhamento',
          'DELIVERY_UNKNOWN': 'Encaminhamento em verificação', 'CLOSED': 'Encerrado'}
TEAMS = {'FINANCE': 'Financeiro', 'TECHNICAL': 'Técnico', 'REVIEW': 'Revisão humana'}
PRIORITIES = {'HIGH': 'prioridade alta', 'NORMAL': 'prioridade normal'}



def transport():
    from gateway.session_context import get_session_env
    values = {k: get_session_env('HERMES_SESSION_' + k.upper()) for k in
              ('platform', 'profile', 'chat_id', 'user_id', 'message_id')}
    if not all(values.values()) or not allowed(values):
        raise ValueError('Esta ferramenta exige o atendimento no grupo Kipper')
    values['user_id_alt'] = get_session_env('HERMES_SESSION_USER_ID_ALT')
    return values


def allowed(source):
    return (source.get('platform') == 'whatsapp' and source.get('profile') == 'kipper-triagem'
            and source.get('chat_id') == json.loads(SECRET.read_text())['chat_id'])


def sender_phone(source):
    for key in ('user_id', 'user_id_alt'):
        sender = str(source.get(key) or '')
        match = re.fullmatch(r'([1-9][0-9]{7,14})(?::[0-9]+)?@(?:s\.whatsapp\.net|c\.us)', sender)
        if match:
            return '+' + match[1]
        if re.fullmatch(r'\+[1-9][0-9]{7,14}', sender):
            return sender
    # Baileys reverse mappings link an opaque LID to a phone in the shared transport.
    for key in ('user_id', 'user_id_alt'):
        lid = re.fullmatch(r'([0-9]+)(?::[0-9]+)?@lid', str(source.get(key) or ''))
        if lid:
            for directory in SESSION_DIRS:
                path = directory / ('lid-mapping-' + lid[1] + '_reverse.json')
                if path.is_file():
                    number = str(json.loads(path.read_text(encoding='utf-8-sig')))
                    if re.fullmatch(r'[1-9][0-9]{7,14}', number):
                        return '+' + number
    raise ValueError('O WhatsApp ainda não disponibilizou o número do remetente. Tente novamente em instantes.')


def connect():
    db = sqlite3.connect(STATE, timeout=5)
    STATE.chmod(0o600)
    db.row_factory = sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS submitted (chat TEXT,sender TEXT,ticket TEXT UNIQUE, PRIMARY KEY(chat,sender,ticket))')
    db.execute('CREATE TABLE IF NOT EXISTS conversations (chat TEXT, phone TEXT, options TEXT NOT NULL, category TEXT, pending TEXT, PRIMARY KEY(chat,phone))')
    db.execute('CREATE TABLE IF NOT EXISTS turns (chat TEXT, phone TEXT, message_id TEXT, reply TEXT, event TEXT, PRIMARY KEY(chat,phone,message_id))')
    db.execute('CREATE TABLE IF NOT EXISTS navigation (chat TEXT, phone TEXT, stage TEXT NOT NULL, snapshot TEXT NOT NULL, PRIMARY KEY(chat,phone))')
    return db


def digest(*values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def api(method, path, data=None):
    config = json.loads(SECRET.read_text())
    target = urlparse(config['url'])
    if target.scheme != 'http' or target.hostname != '172.16.6.1' or target.port != 18081:
        raise ValueError('Destino privado da integração divergente; revisar configuração')
    body = json.dumps(data).encode() if data is not None else None
    connection = http.client.HTTPConnection(target.hostname, target.port, timeout=5)
    try:
        connection.connect()
        connection.sock.settimeout(350 if path.endswith('/process') else 5)
        connection.request(method,path,body=body,headers={
            'Authorization': 'Bearer ' + config['key'], 'Content-Type': 'application/json'})
        response=connection.getresponse()
        payload=response.read(1_000_001)
        if len(payload)>1_000_000:raise ValueError('Resposta privada excedeu limite')
        return response.status,json.loads(payload)
    finally:
        connection.close()



def support_options():
    status, options = api('GET', '/api/support-options')
    if status != 200 or not isinstance(options, list):
        raise ValueError('O catálogo está indisponível. Tente novamente em instantes.')
    options = sorted(options, key=lambda option: (DEFAULT_ORDER.get(option['category'], 3), option['subject'].casefold()))
    if not options:
        raise ValueError('Ainda não há opções de suporte ativas.')
    return options


def menu(options):
    items = [f"{index}. {option['subject']}" for index, option in enumerate(options, 1)]
    return '\n'.join(['Qual é o problema? Responda com o número da opção.', *items])


def normalize_command(text):
    plain = unicodedata.normalize('NFKD', text.casefold())
    return ' '.join(''.join(c for c in plain if not unicodedata.combining(c)).strip(' .!?').split())


def my_tickets(owner):
    status, tickets = api('POST', '/api/whatsapp/tickets/status', owner)
    if status != 200 or not isinstance(tickets, list):
        raise ValueError('A consulta está indisponível. Tente novamente em instantes.')
    return tickets


def status_message(tickets):
    if not tickets:
        return 'Nenhum chamado encontrado para este atendimento.'
    lines = []
    for ticket in tickets[:15]:
        info = [STATUS[ticket['status']], TEAMS.get(ticket['team']), PRIORITIES.get(ticket['priority'])]
        lines.append(ticket['id'] + ' — ' + ', '.join(item for item in info if item))
    heading = 'Seus chamados:' if len(tickets) <= 15 else f'Exibindo 15 de {len(tickets)} chamados, com os abertos primeiro:'
    return '\n'.join([heading, *lines])


def prepare_turn(source, message_id, text):
    phone = sender_phone(source)
    chat = source['chat_id']
    key = (chat, phone)
    turn = (*key, message_id)
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        previous = db.execute('SELECT reply FROM turns WHERE chat=? AND phone=? AND message_id=?', turn).fetchone()
        if previous:
            return previous['reply']
        state = db.execute('SELECT * FROM conversations WHERE chat=? AND phone=?', key).fetchone()
        answer = text.strip()
        event = None
        nav = db.execute('SELECT stage,snapshot FROM navigation WHERE chat=? AND phone=?', key).fetchone()
        stage = nav['stage'] if nav else ('intake' if state else 'main')
        snapshot = json.loads(nav['snapshot']) if nav else []
        command = normalize_command(answer)
        if stage == 'main':
            command = {'1': 'ver status', '2': 'novo chamado', '3': 'encerrar todos'}.get(command, command)

        owner = {'customer': 'wa-' + digest(phone), 'legacyCustomer': 'wa-' + digest(source['user_id'])}
        if command in ('oi', 'ola', 'bom dia', 'boa tarde', 'boa noite', 'menu', 'inicio', 'voltar', 'cancelar'):
            stage, reply = 'main', MAIN_MENU
        elif re.fullmatch(r'(?:(?:eu )?quero (?:fazer |abrir |criar )?(?:um )?|(?:abrir|criar|fazer) (?:um )?)?(?:novo chamado|novo|chamado novo)', command) or command == 'reiniciar':
            options = support_options()
            db.execute('INSERT OR REPLACE INTO conversations(chat,phone,options) VALUES (?,?,?)', (*key,json.dumps(options)))
            stage, reply = 'intake', menu(options)
        elif command in ('status', 'ver status', 'ver status dos meus chamados', 'meus chamados', 'consultar', 'consultar status') or re.fullmatch(r'consultar [0-9a-f-]{36}', command):
            tickets = my_tickets(owner)
            if command.startswith('consultar ') and command != 'consultar status':
                tickets = [ticket for ticket in tickets if ticket['id'] == command.split()[1]]
            stage = 'main'
            reply = status_message(tickets) + '\n\n' + MAIN_MENU
        elif command in ('encerrar todos', 'encerrar todos os chamados', 'encerrar todos os meus chamados', 'encerrar chamados'):
            snapshot = [ticket['id'] for ticket in my_tickets(owner) if ticket['status'] != 'CLOSED']
            if snapshot:
                stage = 'confirm'
                reply = f'Você tem {len(snapshot)} chamado(s) aberto(s). Envie CONFIRMAR para encerrar todos eles ou MENU para voltar.'
            else:
                stage, reply = 'main', 'Você não tem chamados abertos para encerrar.\n\n' + MAIN_MENU
        elif stage == 'confirm' and command == 'confirmar':
            for offset in range(0, len(snapshot), 500):
                status, result = api('POST', '/api/whatsapp/tickets/close',
                                     {'owner': owner, 'tickets': snapshot[offset:offset + 500]})
                if status != 200 or 'closed' not in result:
                    raise ValueError('Não consegui confirmar todo o encerramento. Consulte o status ou envie CONFIRMAR novamente.')
            stage = 'main'
            reply = 'Seu pedido de encerramento foi concluído.\n\n' + MAIN_MENU
        elif stage == 'confirm':
            reply = 'Envie CONFIRMAR para encerrar seus chamados ou MENU para voltar.'
        elif command == 'retomar':
            last = db.execute('SELECT event FROM turns WHERE chat=? AND phone=? AND event IS NOT NULL ORDER BY rowid DESC LIMIT 1', key).fetchone()
            event = last['event'] if last else None
            reply = None if last else MAIN_MENU
        elif stage == 'intake' and state and state['pending'] and text == json.loads(state['pending'])['message']:
            event, reply = state['pending'], None
        elif stage == 'main' or not state or state['pending']:
            stage, reply = 'main', MAIN_MENU
        elif not state['category']:
            options = json.loads(state['options'])
            selected = next((item for i, item in enumerate(options, 1)
                             if answer == str(i) or answer.casefold() == item['subject'].casefold()), None)
            if selected:
                db.execute('UPDATE conversations SET category=? WHERE chat=? AND phone=?', (selected['category'], *key))
                reply = f"Você escolheu {selected['subject']}. Descreva o que aconteceu e como isso afeta o uso."
            else:
                reply = menu(options)
        elif not answer or len(text) > 12000:
            reply = 'Envie uma descrição de até 12.000 caracteres.'
        else:
            identity = 'wa-' + digest(chat, phone, message_id)
            event = json.dumps(dict(source='whatsapp-kipper', eventId=identity, ticketId=identity,
                customerId='wa-' + digest(phone), customerName=(source.get('user_name') or phone).strip()[:120] or phone,
                whatsapp=phone, selectedCategory=state['category'], message=text,
                occurredAt=datetime.now(timezone.utc).isoformat()))
            db.execute('UPDATE conversations SET pending=? WHERE chat=? AND phone=?', (event, *key))
            reply = None
        db.execute('INSERT OR REPLACE INTO navigation VALUES (?,?,?,?)',
                   (*key, stage, json.dumps(snapshot if stage == 'confirm' else [])))
        db.execute('INSERT INTO turns VALUES (?,?,?,?,?)', (*turn, reply, event))
        return reply


async def admit(platform='', source=None, message_id=None, text='', **kwargs):
    if platform != 'whatsapp' or not source or not allowed(source):
        return
    if not message_id or not source.get('user_id'):
        return {'action': 'handled', 'reply': 'O WhatsApp não identificou a mensagem. Envie novamente.'}
    try:
        reply = await asyncio.to_thread(prepare_turn, source, message_id, text)
        if reply is None:
            origin = dict(source, message_id=message_id)
            ticket_id = await asyncio.to_thread(receive_turn, origin)
            # The receipt is durable. Java may keep classifying beyond the gateway reply deadline.
            work = asyncio.create_task(asyncio.to_thread(process_received, ticket_id))
            done, _ = await asyncio.wait({work}, timeout=5)
            if done and (ticket := work.result()):
                reply = status_message([ticket])
            else:
                reply = f'Chamado registrado. Protocolo: {ticket_id}. Use Ver status para acompanhar a análise.'
            reply += '\n\n' + MAIN_MENU
    except ValueError as error:
        reply = str(error)
    except Exception:
        reply = 'Recepção indisponível. Envie RETOMAR para tentar a última descrição ou MENU para ver as opções.'
    return {'action': 'handled', 'reply': reply}


def receive_turn(origin):
    phone = sender_phone(origin)
    key = (origin['chat_id'], phone)
    with closing(connect()) as db:
        row = db.execute('SELECT event FROM turns WHERE chat=? AND phone=? AND message_id=?',
                         (*key, origin['message_id'])).fetchone()
    if not row or not row['event']:
        raise ValueError('Escolha Novo chamado e descreva o problema.')
    status, receipt = api('POST', '/api/events', json.loads(row['event']))
    conflict = status == 409 and receipt.get('outcome') == 'CONFLICT'
    if status not in (200, 201) and not conflict:
        raise ValueError('Recepção inconclusiva. Envie RETOMAR para tentar novamente ou MENU para continuar.')
    with closing(connect()) as db, db:
        if not conflict:
            db.execute('INSERT OR IGNORE INTO submitted VALUES (?,?,?)', (*key, receipt['ticketId']))
        removed = db.execute('DELETE FROM conversations WHERE chat=? AND phone=? AND pending=?', (*key, row['event']))
        if removed.rowcount:
            db.execute("UPDATE navigation SET stage='main',snapshot='[]' WHERE chat=? AND phone=? AND stage='intake'",key)
    if conflict:
        raise ValueError('Evento preservado para revisão humana.\n\n' + MAIN_MENU)
    return receipt['ticketId']


def process_received(ticket_id):
    path = '/api/tickets/' + ticket_id
    try:
        status, detail = api('GET', path)
        if status == 200 and detail['ticket']['status'] == 'RECEIVED':
            api('POST', path + '/process', {})
            status, detail = api('GET', path)
        if status == 200:
            return {k: detail['ticket'].get(k) for k in ('id','status','priority','team','explanation')}
    except Exception:
        return None


def register_ticket(args, **kwargs):
    try:
        ticket_id = receive_turn(transport())
        return json.dumps(process_received(ticket_id) or {'id': ticket_id}, ensure_ascii=False)
    except Exception:
        return json.dumps({'error': 'Consulte o status no menu do atendimento.'}, ensure_ascii=False)


def check_ticket(args, **kwargs):
    try:
        origin = transport()
        ticket = args.get('ticketId', '')
        with closing(connect()) as db:
            found = db.execute('SELECT 1 FROM submitted WHERE chat=? AND sender IN (?,?) AND ticket=?',
                (origin['chat_id'], origin['user_id'], sender_phone(origin), ticket)).fetchone()
        if not found:
            raise ValueError('Chamado não pertence ao atendimento atual')
        status, detail = api('GET', '/api/tickets/' + ticket)
        return json.dumps({'httpStatus': status, 'ticket': detail.get('ticket')}, ensure_ascii=False)
    except Exception:
        return json.dumps({'error': 'Consulta indisponível para este atendimento'})


def register(ctx):
    ctx.register_hook('post_gateway_admission', admit)
    ctx.register_tool(name='register_support_ticket', toolset='kipper_support', handler=register_ticket, schema={
        'name': 'register_support_ticket',
        'description': 'Processa a descrição desta mensagem já coletada no grupo e devolve o protocolo e o estado do Kanban.',
        'parameters': {'type': 'object', 'properties': {}, 'additionalProperties': False}})
    ctx.register_tool(name='check_support_ticket', toolset='kipper_support', handler=check_ticket, schema={
        'name': 'check_support_ticket', 'description': 'Consulta o protocolo deste remetente no grupo.',
        'parameters': {'type': 'object', 'properties': {'ticketId': {'type': 'string'}},
                       'required': ['ticketId'], 'additionalProperties': False}})
