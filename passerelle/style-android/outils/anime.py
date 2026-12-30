import geo
def anime(acc="lavande",taille=None):
    f,e=geo.ACC[acc]; t=f' width="{taille}" height="{taille}"' if taille else ""
    css=[];corps=[];C="animation-timing-function:cubic-bezier(.45,0,.3,1)"
    pc=lambda x:("%.2f"%(x*100)).rstrip("0").rstrip(".")+"%"
    L=[(geo.FOND,f,3)]+[(d,e,2) for d in geo.ENCRE]+[(geo.MOUSTACHE,geo.CREME,2)]; n=len(L)-1
    for i,(d,c,w) in enumerate(L):
        a=.17+.32*(i-1)/n if i else 0; b=a+.17; k=.8+.05*(n-i)/n if i else .87
        z="stroke-dashoffset:1;fill-opacity:0"
        css.append(f"@keyframes f{i}{{0%{{{z};opacity:0}}"+(f"{pc(a)}{{{z};opacity:0}}" if a else "")+f"{pc(a+.001)}{{{z};opacity:1;{C}}}{pc(b)}{{stroke-dashoffset:0;fill-opacity:0;opacity:1}}{pc(b+.07)}{{stroke-dashoffset:0;fill-opacity:1;opacity:1}}{pc(k)}{{stroke-dashoffset:0;fill-opacity:1;opacity:1;{C}}}{pc(k+.1)}{{{z};opacity:1}}{pc(k+.101)},100%{{{z};opacity:0}}}}")
        corps.append(f'<path class="p" d="{d}" pathLength="1" fill="{c}" stroke="{c}" stroke-width="{w}" style="animation-name:f{i}"/>')
    for j,d in enumerate(geo.VAPEUR):
        a=.56+.03*j; b=.72+.03*j; k=.84+.03*j
        css.append(f"@keyframes v{j}{{0%,{pc(a)}{{stroke-dashoffset:1;opacity:0}}{pc(a+.001)}{{stroke-dashoffset:1;opacity:1;{C}}}{pc(b)}{{stroke-dashoffset:0;opacity:1;{C}}}{pc(k)}{{stroke-dashoffset:-1;opacity:1}}{pc(k+.001)},100%{{stroke-dashoffset:-1;opacity:0}}}}")
        corps.append(f'<path class="p v" d="{d}" pathLength="1" fill="none" stroke="{e}" stroke-width="4" style="animation-name:v{j}"/>')
    st=".p{stroke-dasharray:1 1.2;stroke-linecap:round;stroke-linejoin:round;animation:3.6s linear infinite}.v{opacity:0}@media(prefers-reduced-motion:reduce){.p{animation:none;stroke:none}}"+"".join(css)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 104 104"{t} role="img" aria-label="Chargement"><style>{st}</style>{"".join(corps)}</svg>'
