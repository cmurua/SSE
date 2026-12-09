<!-- Versão em português de es/tiempo-real.md (tarefa 7.5). O espanhol é a
     referência: alterar ele primeiro e depois trazer a mudança para cá. -->

# Tempo real

A tela **Tempo Real** mostra as variáveis do reator ao vivo durante uma
operação. Só está disponível com o reator em operação (indicador **EM
OPERAÇÃO**); em qualquer outro estado mostra um aviso (ver "Fim da
operação", mais abaixo).

![Tela do Tempo Real com duas variáveis escolhidas](../img/tiempo-real-pantalla-pt.png)

A tela tem, de cima para baixo:

- à esquerda, o **seletor de variáveis**;
- à direita, a **faixa da operação**, o **painel do núcleo**, os controles
  do gráfico, o **gráfico**, a **barra de rolagem** e o **valor
  instantâneo** de cada variável escolhida.

## Faixa da operação

Acima do gráfico aparecem os dados da operação em andamento: seu
identificador (`Operação`), o horário de `Início`, a `Duração` e o horário
da `Última amostra` recebida.

O campo `Dados` indica se o que se vê está em dia:

- **Ao vivo**: as amostras chegam normalmente.
- **Desatualizados**: passaram mais de 5 segundos sem amostras novas. Abaixo
  se indica há quanto tempo chegou a última.
- **Conectando...**: o sistema está se conectando (ou reconectando) ao
  servidor. Tenta novamente sozinho.
- **Aguardando dados...**: há conexão, mas ainda não chegou nenhuma amostra.
- **Sem variáveis**: não há nenhuma variável escolhida.

## Seleção de variáveis

O seletor mostra as **34 variáveis** do reator, agrupadas por subsistema
(canais de partida e de potência, proteção, monitores de área, circuito do
moderador, barras de controle e supervisão da operação). De cada variável
se vê o nome, o identificador e a faixa; as que são uma **referência** (um
limite fixo, não uma medição) o indicam.

- Clique em uma variável para escolhê-la, e de novo para removê-la.
- `Buscar variável...` filtra a lista por nome, identificador ou grupo. Os
  nomes em espanhol também funcionam: "potencia" encontra `Potência`.
- É possível plotar **até 2 variáveis ao mesmo tempo**. Ao chegar a 2, as
  demais ficam desabilitadas: remova uma para escolher outra.
- As escolhidas aparecem acima, em `Selecionadas`, marcadas **A** e **B**
  com sua cor no gráfico. O **×** ao lado de cada uma a remove.

Ao entrar na tela, a `Potência` já está escolhida.

## Modos do gráfico

Acima do gráfico se escolhe o modo:

- **`Variável vs. tempo`**: a evolução de cada variável no tempo. O gráfico
  mostra os últimos minutos ou segundos, conforme a janela escolhida (ver
  "Janela e rolagem", mais abaixo), e avança a cada amostra (o reator envia
  uma por segundo). Com duas variáveis, cada uma tem seu próprio eixo
  vertical: a A à esquerda e a B à direita.
- **`Variável vs. variável`**: uma variável em função da outra, a A no eixo
  horizontal (X) e a B no vertical (Y). Por exemplo, a potência em função da
  posição de uma barra de controle. Requer 2 variáveis: com uma só, a opção
  fica desabilitada.

![Gráfico no modo variável vs. variável](../img/tiempo-real-xy-pt.png)

O gráfico é montado com as amostras que chegam **desde que a tela é
aberta** (ou desde que a variável é escolhida): no início está quase vazio e
vai se completando até cobrir a janela escolhida. O sistema guarda os
**últimos 5 minutos**; o que aconteceu antes não é mostrado. Para ver a
operação desde o início, abra-a em Históricos quando terminar.

Mudar de modo não interrompe a recepção de dados. Se você estava em
`Variável vs. variável` e remove uma variável, o gráfico passa para
`Variável vs. tempo`; ao escolher outra, volta sozinho ao modo anterior.

## Janela e rolagem

### Janela visível

Ao lado do modo, `Últimos` escolhe quanto tempo o gráfico mostra:
**10 s**, **30 s**, **1 min**, **2 min** ou **5 min**. Ao abrir a tela são
5 minutos. Uma janela curta deixa ver o detalhe dos últimos segundos; uma
longa, a tendência.

A janela se mantém ao mudar de variáveis ou de modo. Em
`Variável vs. variável` são desenhados só os pares da janela. O mínimo, a
média e o máximo do valor instantâneo continuam sendo dos últimos 5
minutos, qualquer que seja a janela.

### Barra de rolagem

Abaixo do gráfico, a barra percorre os 5 minutos guardados das variáveis
escolhidas. Nas pontas se vê a hora da amostra mais antiga e a da mais
recente, e a alça é a janela que está sendo exibida.

- Arraste a alça para a esquerda para ver um momento anterior, ou clique na
  barra para levar a alça até esse ponto.
- Com o teclado, com a alça em foco: ← e ↓ a levam um décimo da janela para
  trás, e → e ↑ para a frente; Page Down volta uma janela inteira e Page Up
  avança uma; Home a leva ao mais antigo e End volta ao vivo.

Com a janela de 5 minutos, ou enquanto o guardado não passa da janela (nos
primeiros segundos), não há nada para percorrer e a barra aparece
desabilitada.

Ao mover a barra para trás, a exibição fica **pausada**: o gráfico fica
parado mesmo que continuem chegando amostras, e o título diz até que hora
está sendo exibido, por exemplo `Exibindo até 10:42:42`. A recepção não é
interrompida: a faixa da operação, o painel do núcleo e o valor instantâneo
continuam mostrando o mais recente. Se o trecho exibido deixa de estar
guardado (porque passaram 5 minutos), a exibição se desloca o necessário
para continuar dentro do guardado.

![Gráfico com a exibição pausada, o título "Exibindo até" e o controle Ao vivo em cinza](../img/tiempo-real-detenido-pt.png)

Mudar a janela com a exibição pausada conserva a hora até a qual se vê.
Mudar de modo também a conserva; mudar de variáveis, por outro lado, volta
ao vivo, porque das variáveis novas não há nada guardado.

### Voltar ao vivo

À direita da barra fica o controle **● Ao vivo**:

- com o ponto **verde**, pulsando, o gráfico acompanha o mais recente;
- com o ponto **cinza**, a exibição está pausada. Clique nele para voltar
  ao vivo com a mesma janela (ao passar o mouse aparece `Voltar ao vivo`).

Também se volta ao vivo levando a alça até a ponta direita, ou com End.

Este controle indica se o **gráfico** acompanha o mais recente. Não o
confunda com o `Ao vivo` do campo `Dados` da faixa da operação, que indica
se **as amostras estão chegando**: com a exibição pausada, os dados
continuam chegando e a faixa continua dizendo `Ao vivo`.

## Marcar um ponto

Para ler o valor exato de um ponto, clique sobre o gráfico: é marcada a
amostra mais próxima do clique, de qualquer uma das duas curvas, com um
círculo e um rótulo que mostra:

- em `Variável vs. tempo`: a variável, a hora da amostra e seu valor com a
  unidade. Uma linha vertical marca o instante;
- em `Variável vs. variável`: "B em função de A", o valor de cada uma e a
  hora.

![Gráfico com um ponto marcado e seu rótulo](../img/tiempo-real-punto-pt.png)

- Um clique em outro lugar move o ponto; um clique sobre o ponto, ou Esc,
  o apaga.
- Com o gráfico em foco (depois de um clique, ou com Tab), as setas ← e →
  passam à amostra anterior ou seguinte da mesma curva. Sem ponto marcado,
  ← marca a última amostra e → a primeira.

Marcar um ponto não pausa o gráfico: o ponto fica sobre sua amostra e se
desloca com o vivo. Ele é apagado quando sai da janela exibida e ao mudar de
variáveis, de modo ou de operação. Para estudar um momento com calma, pause
primeiro a exibição com a barra de rolagem.

## Valor instantâneo

Abaixo do gráfico há um cartão para cada variável escolhida, com:

- seu **valor instantâneo**: o da última amostra recebida, com a unidade;
- o **mínimo**, a **média** e o **máximo** dos últimos 5 minutos.

Se na última amostra uma variável não trouxe dado, é exibido o valor
anterior, com o aviso de que não é da última amostra.

## Painel do núcleo

O painel **Núcleo do reator** mostra o tempo todo, sem precisar escolhê-las,
a posição das **4 barras de controle** e o **nível do moderador** no
núcleo:

![Painel do núcleo com as barras de controle e o nível do moderador](../img/tiempo-real-panel-nucleo-pt.png)

- Cada barra é um canal vertical que se preenche conforme sua posição, de
  0 % (embaixo) a 100 % (em cima), com o valor em número. A cor muda conforme
  a posição. Uma barra cinza não tem dado na última amostra.
- O tanque mostra o nível do moderador, em %, com seu estado: **Nominal**
  (95 % ou mais), **Baixo** (entre 80 % e 95 %) ou **Crítico** (menos de
  80 %).

## Exportar o gráfico

O botão `Exportar PNG` baixa uma imagem do gráfico exatamente como está
naquele momento. A imagem traz o identificador da operação, as variáveis e
o trecho exibido: a janela escolhida ou, com a exibição pausada, o trecho
que está sendo exibido. Se houver um ponto marcado, a imagem o inclui com
seu rótulo. O nome do arquivo também indica a operação, as variáveis e o
trecho, por exemplo:

`SSE_OP-2025-001_POTM4-POSBC1_00h10m00s-00h15m00s.png`

onde os tempos são medidos desde o início da operação. O botão fica
desabilitado enquanto o gráfico não tem dados.

No Tempo Real só se exporta a imagem. Para obter os dados em uma planilha,
abra a operação em Históricos depois que terminar.

## Fim da operação

Quando a operação termina (o reator sai do modo OPERAÇÃO ou ocorre um
SCRAM), a tela deixa de se atualizar e mostra **"Tempo Real não
disponível"**, sem precisar recarregar. A operação fica salva e aparece em
seguida em Históricos; o botão `Ir para Históricos` leva à lista.

![Aviso de Tempo Real não disponível com o reator parado](../img/tiempo-real-no-disponible-pt.png)

Se o reator voltar a operar, a tela se habilita sozinha com a nova operação
e mantém as variáveis que estavam escolhidas. O gráfico começa do zero.

Se o sistema perder a conexão (indicador **SEM CONEXÃO**), a tela mostra
**"Não é possível confirmar o estado do reator"**, com a causa. Isso não
significa que a operação tenha terminado: o sistema tenta novamente sozinho
e volta a mostrar os dados quando a conexão é recuperada.
