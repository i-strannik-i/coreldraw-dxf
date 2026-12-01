import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import ezdxf
sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from corel_alpha.film_layers import FILMS,film_layer_name,layout,nearest_aci,split_existing_dxf
from corel_alpha.worker import process


class FilmLayerTests(unittest.TestCase):
    def test_known_colours_and_unknown_do_not_guess_material(self):
        for rgb,code in FILMS.items():
            self.assertEqual(film_layer_name('CUT_OUT',rgb,True),'CUT_OUT_'+code)
        self.assertEqual(film_layer_name('CUT_OUT',(18,52,86),True),'CUT_OUT')
        self.assertEqual(film_layer_name('CUT_OUT',(18,52,86),True,True),'CUT_OUT_RGB_123456')

    def test_process_layers_and_existing_names_are_preserved(self):
        for name in ['INFO','#','D4','P4_1.5mm','CUT_OUT_8500-020','_DXF_TRASH__']:
            self.assertEqual(film_layer_name(name,(255,237,0),True),name)
        self.assertEqual(film_layer_name('BACK_CUT_IN',(255,237,0),True),'BACK_CUT_OUT_8500-020')
        self.assertEqual(film_layer_name('CUT_OUT',(255,237,0),False),'CUT_OUT')

    def test_existing_dxf_retains_geometry_properties_and_entity_count(self):
        d=ezdxf.new('R2010');d.layers.new('CUT_OUT',dxfattribs={'lineweight':25,'linetype':'CONTINUOUS'})
        for n,rgb in enumerate(FILMS):
            e=d.modelspace().add_lwpolyline([(n*10,0,0,0,.3),(n*10+5,4,0,0,0)],format='xyseb',close=True,dxfattribs={'layer':'CUT_OUT'})
            e.rgb=rgb
        before=[(e.dxf.handle,[tuple(v) for v in e],e.closed,e.dxf.get('elevation')) for e in d.modelspace()]
        report=split_existing_dxf(d)
        self.assertEqual(len(report),4)
        self.assertEqual(before,[(e.dxf.handle,[tuple(v) for v in e],e.closed,e.dxf.get('elevation')) for e in d.modelspace()])
        for e,rgb in zip(d.modelspace(),FILMS):
            layer=d.layers.get(e.dxf.layer)
            self.assertEqual(layer.rgb,rgb);self.assertEqual(e.rgb,rgb)
            self.assertEqual(layer.dxf.color,nearest_aci(rgb));self.assertEqual(e.dxf.color,nearest_aci(rgb))
            self.assertEqual(layer.dxf.lineweight,25)

    def test_colliding_material_name_is_rejected(self):
        values=[dict(layer='CUT_OUT',rgb=(255,237,0)),dict(layer='CUT_OUT_8500-020',rgb=(0,0,0))]
        with self.assertRaises(ValueError):layout(values,True)

    def test_single_film_colour_on_a_design_layer_becomes_cut_out(self):
        for name in ('Layer 1','0','CUT_IN','IN','OUT'):
            specs,routes,report=layout([dict(layer=name,rgb=(255,237,0))],True)
            self.assertEqual(routes,['CUT_OUT_8500-020'])
            self.assertEqual(report[0]['entities'],1)

    def test_multiple_unknown_colours_are_split_across_source_layers(self):
        values=[dict(layer='Layer 1',rgb=(18,52,86)),dict(layer='Layer 2',rgb=(65,43,21))]
        self.assertEqual(layout(values,True)[1],['CUT_OUT_RGB_123456','CUT_OUT_RGB_412B15'])
        self.assertEqual(layout(values[:1],True)[1],['Layer 1'])

    def test_technical_colours_do_not_trigger_splitting(self):
        values=[dict(layer='OUT',rgb=(0,0,0))]
        values += [dict(layer=name,rgb=(255,237,0)) for name in ('D4','INFO','#','P4_1.5mm','V90_0.1mm','B')]
        self.assertEqual(layout(values,True)[1],[c['layer'] for c in values])

    def test_already_assigned_film_counts_as_a_colour(self):
        values=[dict(layer='CUT_OUT_8500-020',rgb=(255,237,0)),dict(layer='Layer 1',rgb=(0,0,0))]
        self.assertEqual(layout(values,True)[1],['CUT_OUT_8500-020','CUT_OUT_RGB_000000'])

    def test_dxf_case_insensitive_material_colour_conflict_is_rejected(self):
        values=[dict(layer='CUT_OUT',rgb=(255,237,0)),dict(layer='cut_out_8500-020',rgb=(0,0,0))]
        with self.assertRaises(ValueError):layout(values,True)

    def test_postcheck_detects_duplicate_created_by_colour_layer_merge(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);pts=[[0,0],[10,0],[10,10],[0,10],[0,0]]
            base=dict(id=1,layer='Layer 1',rgb=[255,237,0],closed=True,segments=[['L',[a,a,b,b]] for a,b in zip(pts,pts[1:])])
            other=copy.deepcopy(base);other.update(id=2,layer='Layer 2')
            packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',target=str(p/'films_alpha.dxf'),film_layers=True,contours=[base,other])
            (p/'geometry.json').write_text(json.dumps(packet));r=process(p)
            self.assertTrue(r['needs_confirmation']);self.assertEqual(r['confirmation_stage'],'review')
            self.assertTrue(r['issue_counts'].get('duplicate'))
            self.assertFalse(Path(packet['target']).exists())

    def test_open_design_path_is_reported_after_routing_to_cut_out(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);a=[0,0];b=[10,0]
            c=dict(id=1,layer='Layer 1',rgb=[255,237,0],closed=False,segments=[['L',[a,a,b,b]]])
            packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',target=str(p/'films_alpha.dxf'),film_layers=True,contours=[c])
            (p/'geometry.json').write_text(json.dumps(packet));r=process(p)
            self.assertEqual(r['confirmation_stage'],'review');self.assertTrue(r['issue_counts'].get('open'))
            self.assertFalse(Path(packet['target']).exists())

    def test_worker_export_round_trip_four_layers_once_each(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);cs=[]
            for i,rgb in enumerate(FILMS):
                pts=[[i*20,0],[i*20+10,0],[i*20+10,10],[i*20,10],[i*20,0]]
                cs.append(dict(id=i+1,layer='CUT_OUT',rgb=list(rgb),closed=True,segments=[['L',[a,a,b,b]] for a,b in zip(pts,pts[1:])]))
            packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',target=str(p/'films_alpha.dxf'),film_layers=True,contours=cs)
            before=copy.deepcopy(packet);(p/'geometry.json').write_text(json.dumps(packet))
            r=process(p);self.assertEqual(before,packet)
            self.assertEqual(r['entities'],4);self.assertEqual(len(r['film_layers']),4)
            d=ezdxf.readfile(packet['target']);self.assertFalse(d.audit().has_errors)
            self.assertEqual({e.dxf.layer for e in d.modelspace()},{'CUT_OUT_'+n for n in FILMS.values()})
            for e,c in zip(d.modelspace(),cs):
                self.assertEqual(e.rgb,tuple(c['rgb']));self.assertEqual(d.layers.get(e.dxf.layer).rgb,tuple(c['rgb']))
                self.assertTrue(e.closed)

    def test_designer_help_contains_the_material_table(self):
        root=Path(__file__).resolve().parent
        for name in ['СПРАВКА_ПО_СЛОЯМ.txt','corel_alpha/AlphaPanel.cs']:
            text=(root/name).read_text(encoding='utf-8-sig')
            for code in FILMS.values():self.assertIn(code,text)
            self.assertIn('CUT_OUT_8500-020',text)


if __name__=='__main__':unittest.main()
