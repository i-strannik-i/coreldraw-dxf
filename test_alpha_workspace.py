from pathlib import Path
import io,zipfile,tempfile,unittest,xml.etree.ElementTree as E
from corel_alpha.workspace import merge_workspace,DOCKER,HOST,BAR,TOGGLE
from test_corel_installer import workspace as beta_workspace
from corel_export.workspace_install import merge_workspace as beta_merge,BAR as BETA_BAR

class AlphaWorkspaceTests(unittest.TestCase):
    def data(self):
        data=beta_workspace();out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as source,zipfile.ZipFile(out,'w') as target:
            for n in source.namelist():
                content=source.read(n)
                if n=='content/workspace.xml':
                    root=E.fromstring(content);v=E.SubElement(root.find('states'),'viewHost',category='view+docker',dock='right');E.SubElement(v,'dockerData',guidRef='unrelated-docker',category='view+docker')
                    content=E.tostring(root,short_empty_elements=False)
                target.writestr(n,content)
        return out.getvalue()
    def test_fresh_workspace_is_registered_and_idempotent(self):
        path=Path('C:/Users/test/CorelDXFAlpha/27/runtime/CorelDXFAlpha.Panel.dll')
        first=merge_workspace(self.data(),path);twice=merge_workspace(first,path)
        with zipfile.ZipFile(io.BytesIO(twice)) as z:
            self.assertEqual(z.read('content/settings.ini'),b'keep-original');root=E.fromstring(z.read('content/workspace.xml'))
        self.assertEqual(len(root.findall('items/itemData[@guid="'+HOST+'"]')),1)
        self.assertEqual(root.find('items/itemData[@guid="'+HOST+'"]').get('type'),'wpfhost')
        self.assertEqual(root.find('dockers/dockerData[@guid="'+DOCKER+'"]').get('userCaption'),'CorelDXF Beta')
        self.assertEqual(len(root.findall('.//dockerData[@guidRef="'+DOCKER+'"]')),1)
        self.assertEqual(len(root.findall('.//toolbar[@guidRef="'+BAR+'"]')),1)
        self.assertIsNotNone(root.find('.//dockerData[@guidRef="unrelated-docker"]'))
    def test_beta_definitions_are_preserved_byte_for_byte(self):
        data=self.data();out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as source,zipfile.ZipFile(out,'w') as target:
            for n in source.namelist():
                content=source.read(n)
                if n=='content/workspace.xml':content=content.replace(b'</commandBars>',b'<commandBarData guid="beta-private" userCaption="CorelDXF"><toolbar><item guidRef="beta-command"/></toolbar></commandBarData></commandBars>')
                target.writestr(n,content)
        with zipfile.ZipFile(io.BytesIO(merge_workspace(out.getvalue(),Path('C:/Alpha/Panel.dll')))) as z:xml=z.read('content/workspace.xml')
        self.assertIn(b'<commandBarData guid="beta-private" userCaption="CorelDXF"><toolbar><item guidRef="beta-command"/></toolbar></commandBarData>',xml)
    def test_assembly_path_is_xml_escaped(self):
        with zipfile.ZipFile(io.BytesIO(merge_workspace(self.data(),Path('C:/A & B/Panel.dll')))) as z:
            root=E.fromstring(z.read('content/workspace.xml'))
        self.assertIn('A & B',root.find('items/itemData[@guid="'+HOST+'"]').get('hostedType'))
    def test_missing_docking_anchor_fails_without_result(self):
        with self.assertRaises(ValueError):merge_workspace(beta_workspace(),Path('C:/Alpha/Panel.dll'))
    def test_legacy_vba_toolbar_is_replaced_by_single_native_beta(self):
        with tempfile.TemporaryDirectory() as temp:
            icons=Path(temp)
            for name in ('CorelDXF.ico','VectorCheck.ico'):(icons/name).write_bytes(b'icon')
            data=beta_merge(self.data(),icons)
        merged=merge_workspace(data,Path('C:/new/Panel.dll'))
        with zipfile.ZipFile(io.BytesIO(merged)) as z:
            xml=z.read('content/workspace.xml').decode();root=E.fromstring(xml)
        self.assertNotIn('SkladCorelDXF.ExportDXF.',xml)
        self.assertIsNone(root.find('commandBars/commandBarData[@guid="'+BETA_BAR+'"]'))
        self.assertEqual(len(root.findall('dockers/dockerData[@guid="'+DOCKER+'"]')),1)
        self.assertIn('CorelDXF Beta',xml)
