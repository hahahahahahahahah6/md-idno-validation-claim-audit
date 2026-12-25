import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from md_idno_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Moldovan IDNO', 'Moldavia IDNO', 'Moldova IDNO', 'md.idno'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate IDNO', 'We check company identification number', 'We verify Monacan TVA'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```python\nvalidate Moldovan IDNO\n```\n~~~\ncheck md.idno\n~~~')), (False, False))

    def test_evidence(self):
        for func in ('validate', 'is_valid'):
            for source in (f'import stdnum.md.idno\nstdnum.md.idno.{func}(x)', f'import stdnum.md.idno as c\nc.{func}(x)', f'from stdnum.md import idno as c\nc.{func}(x)', f'from stdnum.md.idno import {func} as v\nv(x)'):
                self.assertTrue(evidence(source), source)
        for source in ('validate_moldovan_idno(x)', 'is_valid_md_idno(x)', 'check_moldova_idno(x)', 'verify_moldavia_idno(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.md.idno import validate as v\nv = other\nv(x)', 'from stdnum.md import idno as c\nc = other\nc.validate(x)', 'validate_md_idno = other\nvalidate_md_idno(x)', 'broken !', 'from stdnum.md import idno\nidno.compact(x)', 'from stdnum.md import idno\nidno.calc_check_digit(x)'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.mc.tva', 'stdnum.lv.pvn', 'stdnum.luhn', 'stdnum.vatin'):
            package, name = module.rsplit('.', 1)
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_moldovan_idno\nvalidate_moldovan_idno(x)', f'from {package} import {name} as c\nc.validate(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Moldovan IDNO.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.md.idno import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'md_idno_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-md-idno-validation-claim-false'
            self.assertEqual(run().returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Moldovan IDNO.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.md.idno import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-md-idno-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check IDNO.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 2)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 2)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'md_idno_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'md_idno_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.md import idno
        for name in ('compact', 'calc_check_digit', 'validate', 'is_valid'):
            self.assertTrue(callable(getattr(idno, name)))
        for name in ('format', 'checksum', 'calc_check_digits', 'info', 'split', 'mask', 'get_type', 'convert', 'to_vat'):
            self.assertFalse(hasattr(idno, name), name)

    def test_compact_and_calc(self):
        from stdnum.md import idno
        for value, expected in (('1008600038413', '1008600038413'), ('1008 6000 38413', '1008600038413'), ('\t1008600038413\n', '1008600038413'), ('1008-600038413', '1008-600038413'), ('1008.600038413', '1008.600038413'), ('1008_600038413', '1008_600038413'), ('1008\t600038413', '1008\t600038413'), ('MD1008600038413', 'MD1008600038413'), ('\uff11\uff10\uff10\uff18\uff16\uff10\uff10\uff10\uff13\uff18\uff14\uff11\uff13', '1008600038413')):
            self.assertEqual(idno.compact(value), expected)
        self.assertEqual(idno.calc_check_digit(''), '0')
        self.assertEqual(idno.calc_check_digit('1'), '7')
        self.assertEqual(idno.calc_check_digit('100860003841'), '3')
        with self.assertRaises(ValueError):
            idno.calc_check_digit('abc')

    def test_valid_and_errors(self):
        from stdnum.md import idno
        from stdnum.exceptions import InvalidChecksum, InvalidFormat, InvalidLength
        for value in ('1008600038413', '1008 6000 38413', '0000000000000', '\uff11\uff10\uff10\uff18\uff16\uff10\uff10\uff10\uff13\uff18\uff14\uff11\uff13'):
            self.assertEqual(idno.validate(value), idno.compact(value))
            self.assertTrue(idno.is_valid(value))
        for error, values in ((InvalidFormat, ('', '12a', 'MD1008600038413', '1008-600038413', '1008.600038413', '1008_600038413', '1008\t600038413')), (InvalidLength, ('100860003841', '10086000384133')), (InvalidChecksum, ('1008600038412',))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        idno.validate(value)
                    self.assertFalse(idno.is_valid(value))
