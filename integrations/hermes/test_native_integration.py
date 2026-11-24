import asyncio
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('kipper_plugin', Path(__file__).parent/'kipper_plugin'/'__init__.py')
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


class GuidedIntakeTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.source = dict(platform='whatsapp', profile='kipper-triagem', chat_id='test@g.us',
                           user_id='5511999999999:2@s.whatsapp.net', user_name='Maria')
        self.options = [dict(subject='Falha técnica', category='TECHNICAL'), dict(subject='Fatura', category='BILLING')]
        self.events = []
        self.state = 'RECEIVED'
        self.fail_process = False
        self.statuses = []
        self.closures = []
        secret = root / 'config.json'
        secret.write_text(json.dumps({'chat_id': self.source['chat_id']}))
        for name, value in [('SECRET', secret), ('STATE', root/'support.sqlite'), ('SESSION_DIRS', (root,)), ('api', self.api)]:
            change = patch.object(plugin, name, value)
            change.start()
            self.addCleanup(change.stop)

    def api(self, method, path, data=None):
        if path == '/api/whatsapp/tickets/status':
            return 200, self.statuses
        if path == '/api/whatsapp/tickets/close':
            self.closures.append(data)
            return 200, {'closed': len(data['tickets'])}
        if path == '/api/support-options':
            return 200, self.options
        if path == '/api/events':
            self.events.append(data)
            return 201, {'ticketId': 'ticket-1'}
        if path.endswith('/process'):
            if self.fail_process:
                raise TimeoutError()
            self.state = 'FORWARDED'
        return 200, {'ticket': {'id': 'ticket-1', 'status': self.state, 'priority': 'HIGH', 'team': 'TECHNICAL'}}

    def send(self, mid, text, **changes):
        origin = dict(self.source, **changes)
        return asyncio.run(plugin.admit('whatsapp', origin, mid, text))

    def submit(self, mid):
        with patch.object(plugin, 'transport', return_value=dict(self.source, message_id=mid)):
            return json.loads(plugin.register_ticket({}))

    def test_custom_category_appears_by_name_and_sends_its_own_key(self):
        self.options.append(dict(subject='Cartão clonado', category='CAT_f3b56c4a88d712e0'))
        self.assertIn('3. Cartão clonado', self.send('1', 'novo chamado')['reply'])
        self.assertIn('Cartão clonado', self.send('2', '3')['reply'])
        self.send('3', 'Reconheço apenas uma das duas cobranças.')
        self.assertEqual('CAT_f3b56c4a88d712e0', self.events[0]['selectedCategory'])

    def test_menu_selection_and_description_from_transport(self):
        self.assertIn('Novo chamado', self.send('0', 'Oi')['reply'])
        self.assertIn('1. Fatura', self.send('1','2')['reply'])
        self.options.reverse()
        self.assertIn('2. Falha técnica', self.send('2', '9')['reply'])
        self.assertIn('Descreva', self.send('3', '2')['reply'])
        self.assertIn('Descreva', self.send('3', '2')['reply'])
        self.assertEqual([], self.events)
        message = 'Meu produto está indisponível. Meu colega usa +5511888888888.'
        self.assertIn('Encaminhado',self.send('4', message)['reply'])
        self.assertEqual('FORWARDED', self.submit('4')['status'])
        self.assertEqual('+5511999999999', self.events[0]['whatsapp'])
        self.assertEqual('Maria', self.events[0]['customerName'])
        self.assertEqual('TECHNICAL', self.events[0]['selectedCategory'])
        self.assertEqual(message, self.events[0]['message'])
        self.assertIn('Encaminhado',self.send('4', message)['reply'])
        self.submit('4')
        self.assertEqual(self.events[0], self.events[1])
        self.assertIn('Fatura', self.send('5', 'novo')['reply'])

    def test_group_and_sender_isolation(self):
        self.assertIsNone(self.send('1', 'Oi', chat_id='other@g.us'))
        self.assertIsNone(self.send('1', 'Oi', profile='outro'))
        self.send('1', 'Oi')
        self.send('2', '1')
        self.assertIn('Ver status', self.send('3', 'Oi', user_id='5511988888888@s.whatsapp.net')['reply'])
        self.assertIn('error', self.submit('3'))

    def test_lid_requires_transport_mapping(self):
        self.source['user_id'] = '8888888888888@lid'
        self.assertIn('número do remetente', self.send('1', '+5511777777777')['reply'])
        (plugin.SESSION_DIRS[0]/'lid-mapping-8888888888888_reverse.json').write_text('"5511999999999"')
        self.assertIn('Ver status', self.send('1', 'oi')['reply'])
        self.send('n','novo chamado')
        self.source['user_id'] = '5511999999999@s.whatsapp.net'
        self.assertIn('Descreva', self.send('2', 'Fatura')['reply'])

    def test_inconclusive_submission_retains_immutable_event_across_turns(self):
        self.send('1','novo chamado')
        self.send('2','Fatura')
        self.fail_process = True
        self.assertIn('ticket-1',self.send('3','Fatura duplicada.')['reply'])
        self.fail_process = False
        self.assertIn('Encaminhado',self.send('4','retomar')['reply'])
        self.assertEqual(self.events[0], self.events[1])

    def test_legacy_pending_never_blocks_greeting_or_new_ticket(self):
        self.send('1','novo chamado')
        self.send('2','Fatura')
        plugin.prepare_turn(self.source,'3','Descrição anterior')
        self.assertIn('Encerrar todos', self.send('4','Olá!')['reply'])
        self.assertIn('Nenhum chamado', self.send('5','Ver status')['reply'])
        self.assertIn('1. Fatura', self.send('6','Quero fazer um novo chamado')['reply'])
        self.assertIn('Descreva', self.send('7','1')['reply'])
        self.assertIn('ticket-1',self.send('8','Outra descrição')['reply'])
        self.assertEqual(['Outra descrição'],[e['message'] for e in self.events])

    def test_close_requires_sender_confirmation_and_pinned_snapshot(self):
        self.statuses = [dict(id='one',status='REVIEW',team='REVIEW',priority=None),
                         dict(id='old',status='CLOSED',team=None,priority=None)]
        self.assertIn('Em revisão', self.send('1','1')['reply'])
        self.assertIn('CONFIRMAR', self.send('2','3')['reply'])
        self.send('3','confirmar',user_id='5511888888888@s.whatsapp.net')
        self.assertFalse(self.closures)
        self.send('4','menu')
        self.send('5','confirmar')
        self.assertFalse(self.closures)
        self.send('6','encerrar todos os chamados')
        self.statuses.append(dict(id='later',status='RECEIVED',priority=None,team=None))
        first = self.send('7','confirmar')
        self.assertEqual(first, self.send('7','confirmar'))
        self.assertEqual(1,len(self.closures))
        self.assertEqual(['one'],self.closures[0]['tickets'])
        self.assertEqual('wa-' + plugin.digest('+5511999999999'),self.closures[0]['owner']['customer'])


if __name__ == '__main__':
    unittest.main()
