import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'engine'))
from copy import deepcopy
from corel_alpha.contained_duplicates import groups
from corel_alpha.loop_repair import trim
from corel_alpha.diagnostics import quarantine_plan


def shape(sid,segments,closed=False,layer='V_3mm',rgb=None):
    return dict(id=sid,segments=segments,closed=closed,layer=layer,rgb=rgb or [0,0,0])


class ContainedDuplicateTest(unittest.TestCase):
    def example(self):
        p=[[0,0],[2,4],[8,4],[10,0]]
        return [shape(1,[['B',p],['L',[[10,0],[10,0],[0,0],[0,0]]]],True),shape(1,[['B',trim(p,.3,.8)]])]

    def test_whole_trimmed_open_path_can_be_removed(self):
        cs=self.example();original=deepcopy(cs);g=groups(cs)
        self.assertEqual(len(g),1);self.assertEqual(g[0]['members'],[dict(id=1,subpath=0),dict(id=1,subpath=1)])
        self.assertEqual(cs,original)
        self.assertEqual(quarantine_plan(cs)['partial'],{'1':[1]})

    def test_partial_overlap_with_unique_tail_is_not_removed(self):
        cs=self.example();p=cs[1]['segments'][-1][1][-1]
        cs[1]['segments'].append(['L',[p,p,[20,10],[20,10]]])
        self.assertEqual(groups(cs),[])

    def test_no_machining_tolerance_or_cross_layer_matching(self):
        cs=self.example();cs[1]['segments'][0][1][1][1]+=.001
        self.assertEqual(groups(cs),[])
        cs=self.example();cs[1]['layer']='CUT_OUT';self.assertEqual(groups(cs),[])
        cs=self.example();cs[1]['rgb']=[255,0,0];self.assertEqual(groups(cs),[])

    def test_closed_hole_not_removed(self):
        cs=self.example();cs[1]['closed']=True
        self.assertEqual(groups(cs),[])


if __name__=='__main__':unittest.main()
