"""Une image par programme du robot, au style Encre : quelques formes pleines, la couleur choisie, une touche claire.
Grille 160 x 100, objet posé à y = 86. Une seule source pour les SVG (sortie.py).
Chaque forme : (couleur, trait, opacité, tracé) ; trait 0 = forme pleine. Tracés en M L C Z seulement."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "outils"))
from geo import rr
K=.5523
n=lambda v:("%.2f"%v).rstrip("0").rstrip(".")
def ell(cx,cy,rx,ry=None):
    ry=rx if ry is None else ry; a,b=rx*K,ry*K
    return f"M{n(cx-rx)} {n(cy)} C{n(cx-rx)} {n(cy-b)} {n(cx-a)} {n(cy-ry)} {n(cx)} {n(cy-ry)} C{n(cx+a)} {n(cy-ry)} {n(cx+rx)} {n(cy-b)} {n(cx+rx)} {n(cy)} C{n(cx+rx)} {n(cy+b)} {n(cx+a)} {n(cy+ry)} {n(cx)} {n(cy+ry)} C{n(cx-a)} {n(cy+ry)} {n(cx-rx)} {n(cy+b)} {n(cx-rx)} {n(cy)} Z"
def bol(cx,y,w,h,pied=16):
    """bol : bord droit en haut, fond rond"""
    g,d,b=cx-w/2,cx+w/2,y+h
    return f"M{n(g)} {n(y)} L{n(d)} {n(y)} C{n(d)} {n(y+h*.62)} {n(cx+w*.32)} {n(b)} {n(cx+pied)} {n(b)} L{n(cx-pied)} {n(b)} C{n(cx-w*.32)} {n(b)} {n(g)} {n(y+h*.62)} {n(g)} {n(y)} Z"
def dome(cx,y,w,h,k=.62):
    g,d=cx-w/2,cx+w/2; a=w/2*k
    return f"M{n(g)} {n(y)} C{n(g)} {n(y-h*k)} {n(cx-a)} {n(y-h)} {n(cx)} {n(y-h)} C{n(cx+a)} {n(y-h)} {n(d)} {n(y-h*k)} {n(d)} {n(y)} Z"
def onde(x,y,h=13):
    """volute de vapeur, de bas en haut"""
    return f"M{n(x)} {n(y)} C{n(x-4)} {n(y-h*.3)} {n(x+4)} {n(y-h*.6)} {n(x)} {n(y-h)}"
def flamme(cx,b,h):
    w=h*.36
    return f"M{n(cx)} {n(b-h)} C{n(cx+w*.3)} {n(b-h*.68)} {n(cx+w)} {n(b-h*.55)} {n(cx+w)} {n(b-h*.3)} C{n(cx+w)} {n(b-h*.1)} {n(cx+w*.5)} {n(b)} {n(cx)} {n(b)} C{n(cx-w*.5)} {n(b)} {n(cx-w)} {n(b-h*.1)} {n(cx-w)} {n(b-h*.3)} C{n(cx-w)} {n(b-h*.55)} {n(cx-w*.3)} {n(b-h*.68)} {n(cx)} {n(b-h)} Z"
def eclat(cx,cy,r):
    q=r*.18
    return f"M{n(cx)} {n(cy-r)} C{n(cx+q)} {n(cy-q)} {n(cx+q)} {n(cy-q)} {n(cx+r)} {n(cy)} C{n(cx+q)} {n(cy+q)} {n(cx+q)} {n(cy+q)} {n(cx)} {n(cy+r)} C{n(cx-q)} {n(cy+q)} {n(cx-q)} {n(cy+q)} {n(cx-r)} {n(cy)} C{n(cx-q)} {n(cy-q)} {n(cx-q)} {n(cy-q)} {n(cx)} {n(cy-r)} Z"
def pl(c,d,o=1): return (c,0,o,d)
def tr(c,e,d,o=1): return (c,e,o,d)
def L(*p): return "M"+" L".join(f"{n(x)} {n(y)}" for x,y in p)
OMBRE=pl("encre",ell(80,87,37,3.4),.28)
P={}
P["petrir"]=[OMBRE,
 pl("dore",dome(80,54,58,35)), pl("clair",ell(66,33,8,3.6),.55),
 tr("brun",2.4,"M72 44 C77 39 86 39 91 43"), tr("brun",2.4,"M88 50 C92 46.5 97 46.5 100 48.5"),
 pl("accent",bol(80,53,76,33)), pl("profond",rr(40,50,80,7,3.5)), pl("clair",ell(56,68,3,7),.35)]
P["vapeur"]=[OMBRE,
 pl("dore",rr(46,64,68,21,5)), pl("dore",rr(46,42,68,20,5)),
 pl("brun",rr(46,58,68,5,2)), pl("brun",rr(46,80,68,5,2)),
 tr("brun",2,L((60,46),(60,55)),.7),tr("brun",2,L((73.3,46),(73.3,55)),.7),tr("brun",2,L((86.6,46),(86.6,55)),.7),tr("brun",2,L((100,46),(100,55)),.7),
 tr("brun",2,L((60,67),(60,77)),.7),tr("brun",2,L((73.3,67),(73.3,77)),.7),tr("brun",2,L((86.6,67),(86.6,77)),.7),tr("brun",2,L((100,67),(100,77)),.7),
 pl("accent",dome(80,42,64,13)), pl("profond",rr(44,38.5,72,5.5,2.7)), pl("profond",rr(74,25.5,12,5.5,2.7)),
 tr("vap",3.4,onde(62,24)),tr("vap",3.4,onde(80,20)),tr("vap",3.4,onde(98,24))]
P["rissoler"]=[pl("encre",ell(76,60,37,32),.22),
 pl("accent","M99 41 L128 19 C130 17.5 133 18 134.3 20 C135.6 22 135 24.6 133 26 L104 48 Z"),
 pl("accent",ell(74,54,35)), pl("poele",ell(74,54,29)),
 tr("dore",5.5,L((58,44),(68,39))),tr("corail",5.5,L((80,40),(90,46))),tr("corail",5.5,L((56,57),(63,66))),tr("dore",5.5,L((88,57),(83,67))),
 tr("ambre",5.5,L((70,71),(76,73))),
 tr("clair",3,"M66 54 C66 49.5 70 47 74 47 C78 47 82 49.5 82 54"),tr("clair",3,"M70.5 57.5 C70.5 54.5 72 53 74 53 C76 53 77.5 54.5 77.5 57.5")]
P["mixer"]=[OMBRE,
 tr("profond",5,L((103,46),(121,18))),
 pl("accent",bol(80,50,78,36)), pl("profond",ell(80,50,40,14.5)), pl("ambre",ell(80,50.6,35,11.4)),
 tr("clair",3.2,"M80 50 C84 47.5 89 50 86 53 C82 56.8 68 56 66.5 50.5 C65 45 80 42.5 91 44.5 C99 46 102 49.5 100 52.5"),
 pl("clair",ell(54,68,3,7),.35)]
P["smoothie"]=[pl("encre",ell(80,87,26,3.2),.28),
 tr("clair",4,L((84,60),(93,14),(103,11))),
 pl("pale","M58 26 L102 26 L97 80 C96.7 83.4 94.2 86 91 86 L69 86 C65.8 86 63.3 83.4 63 80 Z",.42),
 pl("corail","M60.6 38 C67 35 73 41 80 38 C87 35 93 41 99.4 38 L95.6 78.6 C95.3 81.3 93.3 83 91 83 L69 83 C66.7 83 64.7 81.3 64.4 78.6 Z"),
 pl("clair",ell(72,52,2.2),.6),pl("clair",ell(86,62,2.8),.6),pl("clair",ell(75,71,1.8),.6),
 pl("ambre",ell(61,29,12)),pl("clair",ell(61,29,9.4)),pl("ambre",ell(61,29,7.9)),
 tr("clair",1.7,L((61,21.5),(61,36.5))),tr("clair",1.7,L((54.5,25.2),(67.5,32.8))),tr("clair",1.7,L((67.5,25.2),(54.5,32.8)))]
P["bouilloire"]=[OMBRE,
 tr("profond",5.5,"M58 44 C58 14 102 14 102 44"),
 pl("accent","M106 60 L119 44 C120.5 42 124 42.6 124.5 45.2 C125 47.5 123.5 49 122 51 L108 74 Z"),
 pl("accent",dome(80,72,62,33,.7)), pl("accent",rr(49,68,62,18,2,9)),
 pl("profond",rr(64,37,32,5.5,2.7)), pl("profond",ell(80,33.5,4.2)),
 pl("clair","M80 53 C84 59 88.5 63.5 88.5 69 C88.5 73.8 84.7 77.2 80 77.2 C75.3 77.2 71.5 73.8 71.5 69 C71.5 63.5 76 59 80 53 Z"),
 tr("vap",3.4,onde(126,36,12)),tr("vap",3.4,onde(134,31,12),.6)]
P["mijoter"]=[
 pl("ambre",flamme(62,92,14)),pl("ambre",flamme(80,92,16)),pl("ambre",flamme(98,92,14)),
 pl("accent",rr(36,47,18,8.5,4.2)),pl("accent",rr(106,47,18,8.5,4.2)),
 pl("accent",rr(47,40,66,36,2,13)),
 pl("profond",dome(80,39,70,12)),pl("profond",rr(43,35,74,7.5,3.7)),pl("profond",rr(74,20.5,12,7.5,3.5)),
 pl("clair",ell(58,56,2.6,8),.35),
 tr("vap",3.4,onde(60,21,13)),tr("vap",3.4,onde(100,21,13))]
P["sous-vide"]=[OMBRE,
 pl("pale",rr(40,24,80,62,6,9),.3), pl("ciel",rr(43.5,38,73,44.5,2,6)),
 pl("clair",rr(62,16,36,58,4),.5), pl("profond",rr(60,14,40,7,3.5)),
 pl("corail","M69 34 C75 28 89 30 92 38 C95 47 93 61 84 67 C77 71 68 66 67 56 C66 48 64 40 69 34 Z"),
 tr("clair",2.4,"M72 42 C77 38 84 39 88 43",.85),tr("clair",2.4,"M71 50 C77 46 84 47 89.5 51",.85),tr("clair",2.4,"M73 58 C78 54.5 84 55.5 87.5 58.5",.85),
 pl("clair",ell(52,70,2.6),.7),pl("clair",ell(54,58,1.8),.7),pl("clair",ell(108,63,2.6),.7),pl("clair",ell(106,50,1.8),.7)]
def pot(x,y,w,h,c):
    return [pl("pale",rr(x,y,w,h,5,8),.5),pl("clair",rr(x+3,y+12,w-6,h-15,2,6)),pl(c,rr(x-1.5,y-6,w+3,10,4)),]
P["fermenter"]=[OMBRE]+pot(42,48,34,38,"profond")+pot(80,36,38,50,"accent")+[
 pl("accent",rr(89,60,20,13,3)),pl("profond",rr(50.5,66,17,10,3)),
 pl("corail",ell(99,21,4.6)),pl("corail",ell(91.5,24.5,3.6)),pl("corail",ell(106.5,24.8,3.2))]
P["riz"]=[OMBRE,
 tr("brun",3.6,L((95,46),(126,17))),tr("brun",3.6,L((101,47),(133,24))),
 pl("clair",dome(80,51,62,27)),
 tr("dore",2.3,L((63,42),(67,40))),tr("dore",2.3,L((74,33),(78.5,34))),tr("dore",2.3,L((86,37),(90,35))),tr("dore",2.3,L((76,44),(80.5,43))),tr("dore",2.3,L((92,45),(96,46.5))),
 pl("accent",bol(80,50,76,33)),pl("profond",rr(40,47,80,7,3.5)),pl("profond",rr(65,82,30,5,2.4)),
 tr("clair",2.6,"M52 63 C56 68 60 68 64 63 C68 58 72 58 76 63 C80 68 84 68 88 63 C92 58 96 58 100 63 C102 65.5 104 66.5 106 66.3",.45)]
def oeuf(cx,b,w,h):
    r=w/2; t=b-h; m=b-h*.4
    return f"M{n(cx)} {n(t)} C{n(cx+r*.62)} {n(t)} {n(cx+r)} {n(m-h*.24)} {n(cx+r)} {n(m)} C{n(cx+r)} {n(m+h*.24)} {n(cx+r*.56)} {n(b)} {n(cx)} {n(b)} C{n(cx-r*.56)} {n(b)} {n(cx-r)} {n(m+h*.24)} {n(cx-r)} {n(m)} C{n(cx-r)} {n(m-h*.24)} {n(cx-r*.62)} {n(t)} {n(cx)} {n(t)} Z"
P["oeufs"]=[OMBRE,
 pl("dore",oeuf(58,86,37,48)),pl("clair",ell(50,57,3,6.5),.55),
 pl("clair",oeuf(97,64,38,50)),pl("ambre",ell(97,39,10.5)),pl("clair",ell(93.4,35.2,2.6),.8),
 pl("accent","M75 54 L119 54 C119 66 110 73 102.5 73.5 L103 79 L110 82.5 C112 83.5 111.5 86 109.5 86 L84.5 86 C82.5 86 82 83.5 84 82.5 L91 79 L91.5 73.5 C84 73 75 66 75 54 Z"),
 pl("profond",rr(73,51,48,6,3))]
P["prelaver"]=[OMBRE,
 pl("ciel",ell(60,40,11)),pl("clair",ell(76,33,13)),pl("ciel",ell(93,37,12)),pl("clair",ell(104,45,8)),pl("clair",ell(51,47,7)),
 pl("clair",ell(56.5,35.8,2.8),.8),pl("clair",ell(89.5,32,3),.8),
 pl("ciel",ell(70,14,4.5)),pl("clair",ell(87,17,2.8)),
 pl("accent",rr(43,46,74,40,2,14)),pl("profond",rr(39,44,82,7.5,3.7)),
 tr("profond",6,"M117 55 C129 55 129 73 114 73"),
 pl("clair",eclat(80,68,10.5)),pl("clair",eclat(97,59,4.5),.8)]
P["turbo"]=[pl("profond",ell(80,52,34)),pl("accent",ell(80,52,28)),
 pl("clair","M80 46 C92 40 102 42 107 50 C98 50 90 54 82 58 Z"),pl("clair","M80 58 C68 64 58 62 53 54 C62 54 70 50 78 46 Z"),
 pl("ambre","M86 22 L66 55 L78 55 L73 82 L95 47 L82 47 Z")]
NOMS={"turbo":"Turbo","petrir":"Pétrir","vapeur":"Vapeur","rissoler":"Rissoler","mixer":"Mixer","smoothie":"Smoothie","bouilloire":"Chauffer l'eau","mijoter":"Mijoter","sous-vide":"Sous-vide","fermenter":"Fermenter","riz":"Cuire du riz","oeufs":"Cuire des œufs","prelaver":"Prélaver"}
