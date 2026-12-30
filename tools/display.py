import re

SUPER=str.maketrans('0123456789+-=()NKnmi','⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᴺᴷⁿᵐⁱ')
SUB=str.maketrans('0123456789+-=()kip','₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₖᵢₚ')
SYMBOLS=dict(alpha='α',pi='π',epsilon='ε',gamma='γ',Phi='Φ',chi='χ',ell='ℓ',Delta='Δ',mu='μ',Psi='Ψ',times='×',sim='∼',pm='±',infty='∞',circ='°',bigcirc='◯',log='log',textN='N',mathbf='',mathrm='',text='',textbf='',texttt='',textit='',underline='',rm='',mathcal='',hbox='',bf='')
REPLACE=re.compile(r'\\([A-Za-z]+)')

def script(m):
    content=m[2] or m[3]
    if content=='°':return content
    table=SUPER if m[1]=='^' else SUB
    if all(ord(t) in table for t in content):return content.translate(table)
    return m[1]+content

def formula(raw):
    value=raw.strip().replace(r'\!','').replace(r'\"o','ö')
    value=re.sub(r'\\not\s*=', '≠',value)
    value=re.sub(r'\\mathcal(?=[A-Z])','',value)
    value=REPLACE.sub(lambda m:SYMBOLS.get(m[1],m[0]),value)
    value=re.sub(r'\s*([_^])\s*',r'\1',value)
    for _ in range(4):
        value=re.sub(r'(?<![_^])\{\s*([^{}]*?)\s*\}',r'\1',value)
    value=re.sub(r'([_^])(?:\{\s*([^{}]+?)\s*\}|(\S))',script,value)
    value=re.sub(r'\{([^{}]+)\}',r'\1',value)
    return value.strip() or raw

def title(s):
    s=re.sub(r'\\mathsf(?=[A-Z])','',s)
    if not re.search(r'[$^]',s):return s
    value=re.sub(r'\$([^$\n]+)\$',lambda m:formula(m[1]),s)
    value=re.sub(r'\^(?:\{(\d{1,2})\}|(\d))',lambda m:(m[1] or m[2]).translate(SUPER),value)
    return value.replace('°∘','°').replace('H₂OH2O-','H₂O-').replace('ℓ₀ℓ0-','ℓ₀-').replace('^*','⁎')
