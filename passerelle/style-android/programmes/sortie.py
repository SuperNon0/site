import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "outils"))
import dessins as D, geo
def mel(a,b,k):
    f=lambda h:[int(h[i:i+2],16) for i in (1,3,5)]
    return "#%02x%02x%02x"%tuple(round(x*k+y*(1-k)) for x,y in zip(f(a),f(b)))
THEME={"sombre":"#141B28","clair":"#ffffff"}
CLAIR={"lavande":"#5A48D0"}
def pal(acc,theme):
    a,e=geo.ACC[acc]; s=THEME[theme]
    return {"accent":a,"profond":mel(a,e,.62),"pale":mel(a,"#ffffff",.45 if theme=="sombre" else .8),"encre":e,"vap":"#fbf7ef" if theme=="sombre" else mel(a,"#ffffff",.75),"poele":mel(a,e,.2),"clair":"#fbf7ef","dore":"#e9c48f","brun":"#b98650","ambre":"#f0a64a","corail":"#ef7d6b","ciel":"#63b3ed",
     "fond":mel(a,s,.20 if theme=="sombre" else .26),"halo":mel(a,s,.34 if theme=="sombre" else .46)}
def corps(k,p):
    o=[]
    for c,e,op,d in D.P[k]:
        q=f' opacity="{op}"' if op!=1 else ""
        o.append(f'<path d="{d}" fill="{p[c]}"{q}/>' if not e else f'<path d="{d}" fill="none" stroke="{p[c]}" stroke-width="{e}" stroke-linecap="round" stroke-linejoin="round"{q}/>')
    return "".join(o)
def svg(k,acc="lavande",theme="sombre",fond=True,halo=True,vb="0 0 160 100"):
    p=pal(acc,theme); f=f'<rect width="160" height="100" fill="{p["fond"]}"/>' if fond else ""
    h=f'<path d="{D.ell(80,52,44)}" fill="{p["halo"]}"/>' if halo else ''
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" aria-label="{D.NOMS[k]}">{f}{h}{corps(k,p)}</svg>'
if __name__=="__main__":
    os.makedirs("svg",exist_ok=True)
    for k in D.P: open(f"svg/{k}.svg","w").write(svg(k)); open(f"svg/{k}-clair.svg","w").write(svg(k,theme="clair"))
    h='<body style="margin:0;background:#0B0F17;display:grid;grid-template-columns:repeat(4,1fr);gap:12px;padding:12px;font:16px sans-serif;color:#fff">'
    for t in ("sombre","clair"):
        for k in D.P: h+=f'<div style="border-radius:16px;overflow:hidden;background:{THEME[t]}">{svg(k,theme=t)}</div>'
    open("planche.html","w").write(h)
