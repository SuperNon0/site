"""Le logo de Monsieur cuisine : une seule géométrie (grille 100 x 100) pour le SVG, l'icône Android, le Kotlin et les images."""
K=.5523
def rr(x,y,w,h,r1,r2=None):
    """rectangle arrondi : r1 en haut, r2 en bas"""
    r2=r1 if r2 is None else r2; f=lambda v:("%.2f"%v).rstrip("0").rstrip(".")
    X,Y=x+w,y+h; a,b=r1*(1-K),r2*(1-K)
    p=[("M",x+r1,y),("L",X-r1,y),("C",X-a,y,X,y+a,X,y+r1),("L",X,Y-r2),("C",X,Y-b,X-b,Y,X-r2,Y),("L",x+r2,Y),("C",x+b,Y,x,Y-b,x,Y-r2),("L",x,y+r1),("C",x,y+a,x+a,y,x+r1,y),("Z",)]
    return " ".join(c[0]+" ".join(f(v) for v in c[1:]) for c in p)
def miroir(d):
    out=[];
    import re
    t=re.findall(r"[MLCZ]|-?[\d.]+",d); i=0;n=0
    for x in t:
        if x in "MLCZ": out.append(x); n=0
        else:
            out.append(("%.2f"%(100-float(x))).rstrip("0").rstrip(".") if n%2==0 else x); n+=1
    return " ".join(out)
FOND=rr(0,0,100,100,23)
BOUTON=rr(44.5,24,11,9,4)
COUVERCLE=rr(23,34,54,8,4)
CORPS=rr(27,46,46,31,2,14)
ANSE_G=rr(17,50,13,8,4); ANSE_D=rr(70,50,13,8,4)
MOUSTACHE="M50 57.6 C47.6 53.6 41.6 53 38.6 57 C36.8 59.4 34 59.9 31.8 58.2 C32.2 64.2 38.6 67.8 44.6 65.6 C47.2 64.6 49 63 50 61 C51 63 52.8 64.6 55.4 65.6 C61.4 67.8 67.8 64.2 68.2 58.2 C66 59.9 63.2 59.4 61.4 57 C58.4 53 52.4 53.6 50 57.6 Z"
VAPEUR=["M35 29 C31.5 25.5 38.5 22 35 18.5 C33.6 17 33.8 15.5 35 14","M65 29 C61.5 25.5 68.5 22 65 18.5 C63.6 17 63.8 15.5 65 14"]
ENCRE=[ANSE_G,ANSE_D,CORPS,COUVERCLE,BOUTON]
ACC={"lavande":("#a99bff","#120d2e"),"rose":("#f28dbb","#2a0a1c"),"ambre":("#f0a64a","#1a1206"),"corail":("#ff7a59","#2a0d05"),"or":("#e8c547","#1b1504")}
CREME="#fbf7ef"
def svg(acc="lavande",plein=False,vapeur=False,taille=None):
    f,e=ACC[acc]; t=f' width="{taille}" height="{taille}"' if taille else ""
    fond=f'<rect width="100" height="100" fill="{f}"/>' if plein else f'<rect width="100" height="100" rx="23" fill="{f}"/>'
    c="".join(f'<path d="{d}" fill="{e}"/>' for d in ENCRE)+f'<path d="{MOUSTACHE}" fill="{CREME}"/>'
    if vapeur: c+="".join(f'<path d="{d}" fill="none" stroke="{e}" stroke-width="4" stroke-linecap="round"/>' for d in VAPEUR)
    if plein: c=f'<g transform="translate(10 10) scale(.8)">{c}</g>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"{t} role="img" aria-label="Monsieur cuisine">{fond}{c}</svg>'
