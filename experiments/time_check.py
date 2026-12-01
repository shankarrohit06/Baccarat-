import time
from baccarat.simulate import Settings, run_study, summarize
from baccarat.stops import scan, stop_grid, evaluate_rules
from baccarat.strategies import get
c=get("alt-martingale")
t=time.time(); r=scan(c,{},Settings(max_hands=600),sessions=20000,seed=5,grid=stop_grid(500),workers=4); print("scan",time.time()-t,r["best"],r["plateau"])
t=time.time(); s=run_study(c,{},Settings(stop_after=r["best"]["n"],stop_style=r["best"]["style"]),sessions=20000,seed=5,sample_paths=0,workers=4); print("study",time.time()-t)
t=time.time(); run_study(c,{},Settings(),sessions=5000,seed=5,sample_paths=0,workers=4); print("nostop 5k",time.time()-t)
t=time.time(); e=evaluate_rules(c,{},Settings(max_hands=600),[{"loss_streak_stop":6}]*20,sessions=20000,seed=5,workers=4); print("rules",time.time()-t)
