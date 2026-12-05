import unittest
from copy import deepcopy
from main import evaluate

def event(t,kind,team,player,detail='',incoming=None):
    return {'time':{'elapsed':t,'extra':None},'type':kind,'team':{'id':team},'player':{'id':player},'detail':detail,'assist':{'id':incoming}}

def fixture():
    return {'fixture':{'id':123,'status':{'short':'2H','elapsed':75}},'teams':{'home':{'id':1,'name':'Home'},'away':{'id':2,'name':'Away'}},'goals':{'home':0,'away':1},'events':[event(40,'Goal',2,99,'Normal Goal'),event(74,'subst',1,10,'Substitution 1',11)]}

class Tests(unittest.TestCase):
    def test_qualifies(self):
        a=evaluate(fixture(),{11:'Test player'}); self.assertEqual(len(a),1); self.assertEqual(a[0]['entry_score'],'0–1')
    def test_early(self):
        f=fixture(); f['events'][1]['time']['elapsed']=70; self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_card(self):
        f=fixture(); f['events'].append(event(75,'Card',1,11,'Yellow Card')); self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_bench_card(self):
        f=fixture(); f['events'].append(event(50,'Card',1,11,'Yellow Card')); self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_outgoing_not_incoming(self): self.assertEqual(evaluate(fixture(),{10:'P'}),[])
    def test_goal_mismatch(self):
        f=fixture(); f['goals']['away']=2; self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_same_minute(self):
        f=fixture(); f['events'][0]['time']['elapsed']=74; self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_full_time(self):
        f=fixture(); f['fixture']['status']['short']='FT'; self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_drawing(self):
        f=fixture(); f['goals']['away']=0; f['events'].pop(0); self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_out_again(self):
        f=fixture(); f['events'].append(event(75,'subst',1,11,'Substitution 2',12)); self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_late_stale(self):
        f=fixture(); f['fixture']['status']['elapsed']=85; self.assertEqual(evaluate(f,{11:'P'}),[])
    def test_stoppage(self):
        f=fixture(); f['fixture']['status'].update(elapsed=90,extra=4); f['events'][1]['time'].update(elapsed=90,extra=2); self.assertEqual(len(evaluate(f,{11:'P'})),1)

if __name__=='__main__': unittest.main()
