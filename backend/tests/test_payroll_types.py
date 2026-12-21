import unittest

from app.routes.payroll import PayrollRouter
from app.services.payroll_message_templates import DEFAULT_TEMPLATES, _clean_entry, _merge_with_defaults
from app.services.payroll_types import (
    build_replacements,
    payroll_type_from_filename,
    payroll_type_label,
    render_template,
)


class PayrollTypeFromFilenameTests(unittest.TestCase):
    def test_reads_type_from_new_format(self):
        self.assertEqual(payroll_type_from_filename('EN_5900029_31_11_2026.pdf'), '31')
        self.assertEqual(payroll_type_from_filename('EN_5900029_32_12_2026.pdf'), '32')
        self.assertEqual(payroll_type_from_filename('EN_5900029_21_01_2027.pdf'), '21')
        self.assertEqual(payroll_type_from_filename('/app/processed/Mensal_11_2026/EN_59000291_11_11_2026.pdf'), '11')

    def test_legacy_files_are_monthly(self):
        self.assertEqual(payroll_type_from_filename('005900001_holerite_dezembro_2025.pdf'), '11')

    def test_unknown_type_or_name(self):
        self.assertIsNone(payroll_type_from_filename('EN_5900029_77_11_2026.pdf'))
        self.assertIsNone(payroll_type_from_filename('qualquer.pdf'))

    def test_label(self):
        self.assertEqual(payroll_type_label('31'), 'Adiantamento 13º')
        self.assertEqual(payroll_type_label('xx'), 'Desconhecido')


class ReplacementsTests(unittest.TestCase):
    def test_thirteenth_placeholders(self):
        values = build_replacements('Maria da Silva', '2026-11', '31')
        text = render_template('Olá {primeiro_nome}, segue o {tipo} de {ano} ({competencia}). {desconhecido}', values)
        self.assertEqual(
            text,
            'Olá Maria, segue o adiantamento do 13º salário de 2026 (novembro de 2026). {desconhecido}',
        )

    def test_month_formats(self):
        for value in ('2026-03', '03/2026', '03_2026', 'março_2026'):
            self.assertEqual(build_replacements('Ana', value, '11')['competencia'], 'março de 2026', value)

    def test_unknown_competence_is_kept(self):
        values = build_replacements('', 'desconhecido', None)
        self.assertEqual(values['competencia'], 'desconhecido')
        self.assertEqual(values['nome'], 'Colaborador(a)')
        self.assertEqual(values['tipo'], 'holerite')


class TemplatesTests(unittest.TestCase):
    def test_defaults_exist_for_every_type(self):
        merged = _merge_with_defaults(None)
        for code in ('11', '31', '32', '91'):
            self.assertTrue(merged[code]['whatsapp'])
            self.assertTrue(merged[code]['email_subject'])
            self.assertTrue(merged[code]['email_body'])

    def test_saved_entry_overrides_only_its_type(self):
        merged = _merge_with_defaults({'31': {'whatsapp': ['Oi {nome}'], 'email_subject': 'S', 'email_body': 'B'}})
        self.assertEqual(merged['31']['whatsapp'], ['Oi {nome}'])
        self.assertEqual(merged['11'], DEFAULT_TEMPLATES['11'])

    def test_clean_entry_validation(self):
        cleaned = _clean_entry({'whatsapp': ['  a  ', '', None], 'email_subject': ' x ', 'email_body': 'y'})
        self.assertEqual(cleaned, {'whatsapp': ['a'], 'email_subject': 'x', 'email_body': 'y'})
        with self.assertRaises(ValueError):
            _clean_entry({'whatsapp': ['t'] * 9})
        with self.assertRaises(ValueError):
            _clean_entry({'email_subject': 'linha\nquebrada'})


class SendTypeValidationTests(unittest.TestCase):
    def test_detects_file_of_another_type(self):
        files = [{'filename': 'EN_1_31_11_2026.pdf'}, {'filename': 'EN_2_11_11_2026.pdf'}]
        self.assertEqual(PayrollRouter._find_type_mismatch(files, '31'), 'EN_2_11_11_2026.pdf')
        self.assertIsNone(PayrollRouter._find_type_mismatch(files[:1], '31'))


class _NoUserHandler:
    path = '/api/v1/payrolls/bulk-send'

    def get_authenticated_user(self):
        return None


class ExpiredSessionTests(unittest.TestCase):
    def test_post_without_valid_session_returns_401(self):
        router = PayrollRouter(_NoUserHandler())
        responses = []
        router.send_json_response = lambda data, status=200: responses.append((status, data))
        router.get_request_data = lambda: {'selected_files': [{'filename': 'EN_1_31_11_2026.pdf'}]}
        for path in ('/api/v1/payrolls/bulk-send', '/api/v1/payrolls/send-individual', '/api/v1/payrolls/delete-file'):
            router.handle_post(path)
        self.assertEqual([status for status, _ in responses], [401, 401, 401])


if __name__ == '__main__':
    unittest.main()


class VacationTypeTests(unittest.TestCase):
    def test_vacation_type_is_complete(self):
        from app.services.payroll_formatter import PayrollFormatter
        from app.services.payroll_types import PAYROLL_TYPES
        self.assertEqual(payroll_type_label('21'), 'Férias')
        self.assertEqual(PayrollRouter.PAYROLL_TYPE_DIRS['21'], PAYROLL_TYPES['21']['dir'])
        self.assertEqual(PayrollFormatter.PAYROLL_TYPES['21'], PAYROLL_TYPES['21']['dir'])
        self.assertEqual(PayrollRouter._parse_period_from_filename('EN_5900029_21_01_2027.pdf'), ('21', 1, 2027))
        self.assertTrue(DEFAULT_TEMPLATES['21']['whatsapp'])
        self.assertIn('férias', DEFAULT_TEMPLATES['21']['email_subject'])

    def test_every_type_has_default_templates(self):
        from app.services.payroll_types import PAYROLL_TYPES
        self.assertEqual(set(DEFAULT_TEMPLATES), set(PAYROLL_TYPES))
