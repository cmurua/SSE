<!-- Versão em português de es/historicos.md (tarefa 7.5). O espanhol é a
     referência: alterar ele primeiro e depois trazer a mudança para cá. -->

# Históricos

Em **Históricos** são consultadas as operações passadas do reator: é
possível percorrê-las amostra por amostra, reproduzi-las como um vídeo e
exportá-las como imagem ou planilha.

Só aparecem as **operações encerradas**. A operação em andamento é
acompanhada no Tempo Real e entra na lista assim que termina.

## Lista de operações

![Lista de operações com o painel de critérios de busca](../img/historicos-listado-pt.png)

A lista mostra primeiro as operações mais recentes, 20 por página. De cada
operação se vê:

- `ID`: seu identificador, por exemplo `OP-2025-001`;
- `Operação`: seu nome;
- `Data`: o dia, o horário de início e a duração;
- `Operador`: quem a realizou;
- `Amostras`: quantas amostras foram registradas (uma por segundo).

O botão `Ir para a operação` abre o detalhe. Com as setas e os números de
baixo se muda de página.

## Critérios de busca

No painel `Critérios de busca` é possível filtrar por:

- **`De` e `Até`**: o dia em que a operação começou. Os dois dias são
  incluídos. É possível preencher só um: só `De` mostra as operações a
  partir desse dia, e só `Até`, as anteriores. `De` não pode ser posterior a
  `Até`, e nenhuma das duas pode ser posterior a hoje.
- **`ID ou nome`**: mostra as operações cujo identificador ou nome contém o
  texto digitado, sem diferenciar maiúsculas de minúsculas. Por exemplo,
  `2025` encontra todas as de 2025.

Os filtros são aplicados com `Aplicar filtros` (ou com Enter) e removidos
com `Limpar`. Se nenhuma operação corresponder, a lista indica isso.

Os filtros e a página ficam no endereço da página. Assim, o botão Voltar do
navegador volta à busca anterior, e é possível salvar ou compartilhar o link
de uma busca.

## Detalhe de uma operação

O detalhe mostra no topo os dados da operação: nome, operador, duração,
quantidade de amostras e as notas que o operador tenha deixado. `Voltar à
lista` retorna à lista com os mesmos filtros e na mesma página.

![Detalhe de uma operação histórica](../img/historicos-detalle-pt.png)

Abaixo está o mesmo visualizador do Tempo Real (ver a seção Tempo real):

- o **seletor de variáveis**, com até 2 variáveis ao mesmo tempo;
- os modos **`Variável vs. tempo`** e **`Variável vs. variável`**;
- o **painel do núcleo**, com as barras de controle e o nível do moderador;
- o **valor instantâneo** de cada variável escolhida;
- o **ponto marcado**, para ler o valor de uma amostra (ver "Marcar um
  ponto", mais abaixo).

A janela visível e a barra de rolagem são só do Tempo Real: aqui o trecho
exibido é a janela de análise.

A diferença é que aqui o painel do núcleo e os valores instantâneos mostram
o instante em que está o **cursor** da reprodução, e o mínimo, a média e o
máximo são calculados sobre toda a janela de análise.

Ao abrir uma operação, a janela de análise é a operação inteira e o cursor
está no final: se vê a operação completa.

## Janela de análise

A **janela de análise** é o trecho da operação que se estuda. O gráfico, as
estatísticas e a exportação se referem sempre a ela.

![Janela de análise e controles de reprodução](../img/historicos-ventana-pt.png)

Para escolher o trecho:

- digite o `Início (min)` e o `Fim (min)`, em minutos desde o início da
  operação (aceitam decimais, para operações curtas). O que for digitado é
  aplicado ao sair do campo ou com Enter; Escape o descarta;
- ou arraste as duas alças da barra `Intervalo`. Elas também se movem com as
  setas do teclado.

No cabeçalho do quadro se resume a janela escolhida: de qual a qual minuto
vai, quanto dura e quantas amostras tem.

Em janelas longas (mais de umas 2000 amostras), o gráfico mostra **médias**
de vários segundos em vez de cada amostra, para desenhar rápido. As
estatísticas indicam isso ("sobre médias de N s"). Ao reduzir a janela,
volta-se a ver cada amostra. A exportação da tabela sempre inclui todas as
amostras.

## Reprodução

A operação pode ser reproduzida **como um vídeo**: o gráfico vai sendo
desenhado do início da janela até o cursor, e o painel do núcleo e os
valores instantâneos acompanham o cursor.

- **Reproduzir / Pausar** (o botão redondo ▶): inicia ou para a reprodução.
  Se o cursor estiver no final da janela, começa do início.
- `Reiniciar`: leva o cursor ao início da janela, em pausa.
- **Velocidade**: quantos segundos da operação passam a cada segundo real.
  As opções são **1×** (tempo real), **10×**, **60×** (um minuto de
  operação por segundo, a velocidade inicial) e **600×** (dez minutos por
  segundo).
- **Barra do cursor**: arraste-a para ir a qualquer instante, mesmo durante
  a reprodução. Ao lado se vê a posição do cursor.

A reprodução para ao chegar ao final da janela.

## Marcar um ponto

Como no Tempo Real, um clique sobre o gráfico marca a amostra mais próxima e
mostra seu valor em um rótulo; outro clique o move, e um clique sobre o
ponto ou Esc o apaga. Com o gráfico em foco, as setas ← e → passam à
amostra anterior ou seguinte. O rótulo e o uso do teclado são explicados em
"Marcar um ponto", na seção Tempo real.

Em Históricos, além disso:

- o ponto é apagado ao mudar de variáveis ou de modo, ou se fica fora da
  janela de análise;
- se o gráfico mostra médias (janelas longas) e a janela é movida, o ponto
  passa à amostra mais próxima em vez de se perder;
- durante a reprodução, um ponto marcado mais adiante que o cursor não
  aparece até que o cursor o alcance.

## Exportação

Acima do gráfico há dois botões:

- **`Exportar PNG`**: baixa uma imagem do gráfico **exatamente como está**:
  do início da janela até o cursor. A imagem traz a operação, as variáveis,
  a janela e a posição do cursor. Se um ponto marcado estiver visível, a
  imagem o inclui com seu rótulo.
- **`Exportar tabela`**: baixa um arquivo **CSV** com **todas as amostras da
  janela inteira** (não só até o cursor, e sem médias), com as variáveis
  escolhidas. Se não houver nenhuma escolhida, inclui as 34 variáveis do
  reator.

O nome dos arquivos indica a operação, as variáveis e a janela, em tempo
desde o início da operação. Por exemplo:

`SSE_OP-2025-001_LOGA1-POTM4_00h05m00s-01h30m00s.csv`

O CSV está preparado para abrir com dois cliques em uma planilha configurada
em espanhol ou português (Excel ou LibreOffice Calc). O formato é o mesmo em
qualquer idioma do SSE:

- as colunas são separadas por ponto e vírgula (`;`) e os decimais usam
  vírgula;
- a primeira linha tem os nomes das colunas: `timestamp` e uma coluna por
  variável com sua unidade, por exemplo `POTM4 [W]`;
- há uma linha por amostra (uma por segundo);
- o `timestamp` está no formato ISO 8601 e em **horário UTC**, não no
  horário da Argentina (UTC−3): `2025-03-14T13:05:00.000+00:00` corresponde
  às 10:05 em Córdoba;
- se uma variável não tiver dado em uma amostra, a célula fica vazia (não é
  um zero).
