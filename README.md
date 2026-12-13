# reels-ediane

Pipeline automático dos Reels de @edianebernhardt_ugc (maternidade com bebê de 0 a 2 anos como eixo, com moda e gastronomia; tom leve e bem-humorado).

- `engine/setup_voz.sh` instala a voz feminina pt-BR (Kokoro, voz "pf_dora").
- `engine/render_reel.py roteiro.json saida.mp4 --exigir-voz` gera o Reel 1080x1920 a 30 fps.
- `engine/stills.py roteiro.json sheet.png` gera uma prévia com uma tela por cena.
- Cenas: `hook`, `point`, `lista` (passo a passo, checklist), `receita` (título, meta e ingredientes) e `cta`.
- Voz gravada pela Ediane: `"narracao_arquivo": "audios/arquivo.m4a"` no roteiro substitui a voz sintética.
- `roteiros/` guarda os roteiros (JSON), `videos/` os MP4 publicados, `estoque/` os Reels atemporais de reserva.
- `historico.md` registra cada post para não repetir temas.

Paleta (tirada da foto de perfil): âmbar #F3864A, terracota #D26A37, castanho #78402C, nude #CA8D74, café #2A120C, creme #FFF4EA.

Os vídeos são servidos via jsDelivr:
`https://cdn.jsdelivr.net/gh/bryandbernhardt/reels-ediane@<commit>/videos/<arquivo>.mp4`
