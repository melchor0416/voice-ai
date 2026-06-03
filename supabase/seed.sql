-- Dev seed data for M1 inbound receptionist testing

INSERT INTO clinics (id, name, twilio_number, address, hours, pms_type, npi, tin, agent_config)
VALUES (
    '11111111-1111-1111-1111-111111111111',
    'Sunrise Dental (Dev)',
    '+12182202477',
    '123 Main Street, Austin, TX 78701',
    'Mon–Fri 8am–5pm, Sat 9am–1pm',
    'mock',
    '1234567890',
    '12-3456789',
    '{
        "receptionist": {
            "greeting": "Good morning, thank you for calling Sunrise Dental. How can I help you today?",
            "escalation_number": "+15555550199"
        }
    }'::jsonb
)
ON CONFLICT (twilio_number) DO NOTHING;

INSERT INTO patients (id, clinic_id, pms_patient_id, display_name)
VALUES
    (
        '22222222-2222-2222-2222-222222222222',
        '11111111-1111-1111-1111-111111111111',
        'mock_patient_001',
        'Jane Doe'
    ),
    (
        '33333333-3333-3333-3333-333333333333',
        '11111111-1111-1111-1111-111111111111',
        'mock_patient_002',
        'John Smith'
    );
