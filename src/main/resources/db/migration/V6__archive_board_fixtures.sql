ALTER TABLE tickets ADD COLUMN archived_from_board BOOLEAN NOT NULL DEFAULT FALSE;

-- WhatsApp exercises confirmed by the owner or recorded in the acceptance reports.
UPDATE tickets SET archived_from_board = TRUE
WHERE source = 'whatsapp-kipper' AND id IN (
    'c31223f0-93df-4a08-971e-d9507d66cdae',
    '1cd1e43c-4e0c-4530-9c03-d188bf674c59',
    '5536a700-0676-4200-b4b6-d7c9ae01c062',
    '65537da3-fc4a-4ed2-aa51-6b6d19acc8c5',
    '0624281a-3a52-4e37-b601-5f88cca0b50f'
);

UPDATE tickets SET archived_from_board = TRUE WHERE source = 'ai-acceptance';

CREATE VIEW operational_board_tickets AS
SELECT t.* FROM tickets t
WHERE t.archived_from_board = FALSE
  AND t.source NOT IN ('ai-acceptance', 'panel-test', 'whatsapp-test')
  AND (t.delivery_adapter IS NULL OR t.delivery_adapter <> 'demo')
  AND NOT EXISTS (
      SELECT 1 FROM analyses a WHERE a.ticket_id = t.id AND a.adapter = 'demo'
  );
