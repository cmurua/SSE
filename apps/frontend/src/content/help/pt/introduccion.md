<!-- Versão em português de es/introduccion.md (tarefa 7.5). O espanhol é a
     referência: alterar ele primeiro e depois trazer a mudança para cá. -->

# Introdução

O Sistema de Apoio ao Ensino (SSE) mostra as variáveis operacionais do
reator nuclear de pesquisa RA-0 da Universidad Nacional de Córdoba. Foi
pensado para que estudantes e professores acompanhem ao vivo as aulas
práticas e os experimentos do reator e consultem depois as operações
passadas.

Pelo menu superior se acessa as seções do sistema:

- **Tempo Real**: as variáveis do reator ao vivo, enquanto há uma operação
  em andamento.
- **Históricos**: as operações encerradas, para percorrê-las e exportar seus
  dados.
- **Ajuda**: este guia.
- **Conheça o RA-0**: informações gerais sobre o reator.

O logo `SSE` leva à tela Início, e o ícone **?** a esta Ajuda.

## Um sistema somente leitura

O SSE é um sistema **somente leitura**: mostra o que os instrumentos do
reator medem, mas não permite controlá-lo nem alterar nenhum dado. Nada do
que se faça no sistema tem efeito sobre a planta.

## Acesso

Para entrar se usa a **conta da UNC**, a mesma dos outros sistemas da
Universidade. Não é preciso criar um usuário à parte.

1. Na tela de acesso, pressione `Entrar com conta UNC`.
2. O navegador vai para o Autenticador da UNC. Digite ali seu usuário e sua
   senha.
3. Após a validação, você volta ao SSE, na tela que queria abrir.

Se você já entrou em outro sistema da UNC no mesmo navegador, o Autenticador
pode não pedir a senha de novo.

O SSE nunca recebe nem guarda sua senha: o acesso é sempre feito no
Autenticador da UNC. Por isso, se você a esqueceu ou precisa trocá-la, deve
fazê-lo pelos canais da UNC, não no SSE.

Se o acesso não for concluído, a tela de acesso mostra o motivo:

- **Não foi possível concluir o acesso**: tente novamente.
- **O Autenticador da UNC não está disponível**: o problema é do
  Autenticador. Aguarde alguns minutos e tente novamente.
- **A sessão foi encerrada**: a sessão expirou. Entre novamente.

Para sair, use `Sair` no menu superior. A sessão também é encerrada no
Autenticador da UNC, então o próximo acesso volta a pedir usuário e senha.
Em um computador compartilhado, sempre encerre a sessão ao terminar.

## Encerramento da sessão por inatividade

Depois de **5 minutos sem atividade**, o sistema encerra a sessão sozinho.
Conta como atividade usar o sistema: mover o mouse, clicar, digitar, rolar a
tela ou tocá-la em um celular ou tablet.

**Acompanhar o Tempo Real ao vivo também conta como atividade**, mesmo sem
tocar em nada: enquanto você estiver no Tempo Real, com a aba visível e
chegando dados de uma operação em andamento, a sessão não é encerrada. Assim
é possível acompanhar uma aula prática inteira sem mexer o mouse.

Não contam como atividade:

- Uma aba do SSE que não está visível (atrás de outra aba ou com a janela
  minimizada), mesmo que seja a do Tempo Real.
- Deixar aberta qualquer outra tela sem usá-la, por exemplo Início ou a
  Ajuda.
- A reprodução de uma operação histórica: não é ao vivo.

**Aviso prévio.** Aos 4 minutos sem atividade aparece um aviso com uma
contagem regressiva de 60 segundos e duas opções:

- `Continuar conectado`: a sessão continua aberta e a contagem recomeça.
- `Sair agora`: encerra a sessão no mesmo momento.

Se ninguém responder, ao terminar a contagem a sessão é encerrada, também no
Autenticador da UNC, e você volta à tela de acesso com a mensagem "Sua
sessão foi encerrada por inatividade".

Se o SSE estiver aberto em várias abas, a atividade em qualquer uma delas
mantém a sessão em todas, e o aviso aparece e se fecha em todas ao mesmo
tempo.

O servidor também controla a inatividade do seu lado. Se o computador
entrar em suspensão ou o navegador for fechado, ao voltar depois de 5
minutos será preciso entrar de novo.

## Estado do reator

O indicador da barra superior mostra o tempo todo, em qualquer tela, se o
reator está em operação:

![Barra superior com o indicador do estado do reator em operação](../img/introduccion-estado-reactor-pt.png)

- **EM OPERAÇÃO** (ponto verde pulsando): há uma operação em andamento. O
  Tempo Real mostra os dados ao vivo.
- **PARADO** (ponto cinza pulsando): o reator não está em operação. O Tempo
  Real não está disponível; as operações anteriores são consultadas em
  Históricos.
- **SEM CONEXÃO** (ponto âmbar parado): o sistema não sabe em que estado o
  reator está. Pode ser porque a conexão com o servidor foi perdida ou
  porque o servidor deixou de receber o sinal do reator; ao passar o mouse
  sobre o indicador se vê qual das duas. **Não significa que o reator esteja
  parado.** O sistema tenta novamente sozinho e o indicador se atualiza
  assim que o sinal volta.
- **CONECTANDO** (ponto cinza parado): o sistema está consultando o estado
  do reator. Aparece por alguns instantes ao abrir o SSE.

O indicador se atualiza sozinho, sem recarregar a página. O ponto pulsa
quando o sinal está em dia; se fica parado, não há dados do reator. O
estado vem do SERMO, o sinal com que o reator avisa que está em modo
OPERAÇÃO (ver o Glossário).

## Idioma

O SSE está em espanhol, inglês e português. Para mudar de idioma, use o
botão com a bandeira, à direita do indicador do reator: a mudança é aplicada
na hora, sem recarregar a página, e fica lembrada para a próxima vez.
