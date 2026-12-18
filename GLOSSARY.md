# Peladex

O histórico de um grupo de pelada: os dias jogados, os times de cada dia, os jogos, quem marcou e as estatísticas que saem disso.

## Language

**Pelada**:
Um dia de jogo de um grupo, com os times, os jogos e os gols daquele dia.
_Avoid_: rodada, evento

**Nível de anotação**:
Até onde uma **Pelada** foi anotada: só o placar, placar e quem fez os gols, ou placar, gols e assistências. Cada nível contém o anterior, e uma estatística só conta as **Peladas** cujo nível a cobre.
_Avoid_: período de anotação, flags de anotação

**Nível de anotação padrão**:
O **Nível de anotação** que uma **Pelada** nova recebe no grupo. Trocá-lo não muda as **Peladas** que já existem.
