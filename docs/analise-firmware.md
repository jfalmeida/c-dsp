# Análise do firmware do C-DSP 8x12 DL (v2.11, main board)

Feito a 24/12/2026 por análise estática do `upgrade2.hex` (PIC32) e dos plugins oficiais DL v1.14 e normal v1.7. **Nada testado no DSP real.** Corrigido no mesmo dia: a primeira versão dizia que o programa do DSP não vinha nos pacotes e tinha vários comandos mal identificados.

## Conclusão

1. **O Dirac está no programa do SHARC, e esse programa vem dentro do instalador do plugin**: `add/minidsp.bin`, 141 544 bytes no DL e 72 580 no normal. O plugin envia-o ao DSP quando a versão não é a dele ("Synchronize & Upgrade"). É por isso que instalar um plugin ou o outro, e sincronizar, liga ou tira o Dirac.
2. **O `upgrade2.hex` não faz áudio.** É o gestor de USB, flash, cartão SD, comando com fios e IV.
3. **Os 896 itens do plugin cobrem as 1976 palavras do preset.** Não há parâmetros guardados por nomear. O compressor por saída existe no mapa e o plugin esconde-o; a nossa app mostra-o. Falta provar que o SHARC o aplica.

## Onde está cada coisa do Dirac

| Peça | Onde | Como se sabe |
|---|---|---|
| Motor (os filtros a correr) | Programa do SHARC, `add/minidsp.bin` do plugin DL | Quase o dobro do tamanho do normal; o código do plugin lê este ficheiro e envia-o |
| Filtros calculados na medição | Flash do aparelho, por preset | Comando `39 [canal]` pergunta ao SHARC o tamanho e o endereço do filtro do canal; `3A [canal] [dados]` grava-o nesse sítio, no preset ativo |
| Configuração (canais, nomes, slots) | Flash do aparelho, a partir de `0xC0000` | O plugin lê-a com `3D` e escreve-a em blocos |
| Ligação ao Dirac Live | Programa `add/minidsp_dirac`, só no plugin DL | Traz os nomes dos ficheiros do SDK da Dirac; recebe os filtros do Dirac Live e tem funções para escolher e apagar slots |
| Ligar e desligar | Comando `3F`: 0 ou 1 fixa, 2 ou mais alterna | Firmware |

O firmware da main board também muda entre os dois pacotes: o DL tem 2952 bytes a mais e cinco comandos que o normal não tem (`39`, `3A`, `3F`, `43`, `44`). Os dois ficheiros têm a mesma versão e data no nome (`v2_11_23Oct2020`) mas não são iguais.

### Envio do programa do DSP
Sequência do plugin (`load_program_data`): `02 24`, depois blocos `11` com o conteúdo de `minidsp.bin`, depois `07`. O `24` arruma a flash para dar espaço ao programa novo. **A nossa app não envia nenhum destes dois, e não deve.** Trocar de programa faz-se com o plugin oficial.

## Como o firmware recebe comandos

- Trama USB: `[tamanho][comando][dados...][checksum]`. O comando é o byte 1.
- Despacho em 0x9D020368: `comando < 0x4A` (senão → erro, resposta `00`). Tabela de saltos em 0x9D020390, 74 entradas. **43 comandos** têm handler real; os outros 31 caem no handler de erro 0x9D021440.
- Epílogo comum 0x9D021460 devolve `resposta[0]` (o primeiro byte, com sinal).
- Primitivas centrais: **0x9D01A1C0** fala com o SHARC (ler/escrever por endereço, via mailbox em 0xA0001C80 / 0xA0000308); **0x9D028948** lê de flash; **0x9D028BFC** escreve em flash; **0x9D0264A0** traduz endereço→posição em flash.

## Escrita de parâmetros — sem validação de endereço (0x9D01B51C)

Confirma e completa o que já tínhamos. A escrita (`13`/`30`) lê o byte de flags no 1.º byte do endereço:
- **bit 0x40** = não escrever no SHARC (só flash);
- **bit 0x20** = não gravar em flash (só SHARC, a tocar);
- `80` (o que o plugin envia) = os dois.

**Não há verificação de gama de endereços.** Com a flag `0x20` (só a tocar), qualquer endereço de 16 bits chega ao SHARC. Se o SHARC tiver registos ou modos para lá do que o plugin usa, são alcançáveis — mas não dá para saber quais sem o firmware do SHARC. A região 0xFF00–0xFFFF é usada para estado e handshake (versão, Dirac, carga), não para parâmetros guardados.

## Tabela completa dos 43 comandos

Coluna "Plugin": **sim** = visto nas capturas ou documentado; **não** = não usado pelo plugin (candidato); **interno** = só serve a sincronização ou o painel remoto, não é funcionalidade de utilizador.

| Cmd | O que faz | Plugin | Útil para nós? |
|---|---|---|---|
| 0x01 | Escrita I2C a um chip da placa (dev 1) | não | Não. Baixo nível, arriscado |
| 0x02 | Leitura I2C do mesmo chip | não | Não |
| 0x03 | **Reiniciar/reset do DSP** (resposta 02 AA) | upgrade | Sim, utilitário (botão "reiniciar DSP") |
| 0x04 | Escrita em bloco para endereço (SHARC+flash) | sim | Já usamos (ex.: carimbo FFC8, FFE7, FF80/86) |
| 0x05 | **Leitura em bloco** de um endereço | sim | Já usamos (leitura principal). Lê também o nome e a data das sessões Dirac em `F000` |
| 0x06 | Stream de config para flash (sincronização) | sim | Interno da sincronização |
| 0x07 | Marcador de fase da sincronização | sim | Interno |
| 0x08 | **Ler o preset guardado da flash** (read-back) | **não** | **Já é a base do nosso fetch.** O plugin nunca lê de volta |
| 0x0B | Operação de slot via SHARC+flash | interno | Não |
| 0x11 | **Programa do SHARC** para a flash | sim (upgrade) | **Não enviar** |
| 0x12 | Stream de parâmetros para a flash (sincronização) | sim | Interno |
| 0x13 | **Escrita de parâmetro** (int/float) c/ flags 0x20/0x40 | sim | Já usamos |
| 0x14 | **Ler medidores** | sim | Já usamos |
| 0x17 | Mute geral | sim | Já usamos |
| 0x19 | Escrita de bypass de filtro | sim | Já usamos |
| 0x1F | Põe uma flag de modo (global -0x7fec) | não | Desconhecido; sem efeito visível |
| 0x20 | Envia uma mensagem no barramento CAN da placa (id 0x201, até 8 bytes) | não visto | Não. Provavelmente para o comando com fios |
| 0x24 | Arruma a flash antes de receber um programa novo do SHARC | sim (upgrade) | **Não enviar** |
| 0x25 | Trocar de preset (resposta 02 AB) | sim | Já usamos |
| 0x26 | Ler o preset ativo | não visto | Já temos: a app lê `FFD8` em contínuo e segue o comando com fios e o IV em cerca de 1 s |
| 0x27 | Flag (-0x7efc) que agenda recarregar no loop | interno | Não |
| 0x28 | **Copiar filtros dentro do DSP** (origem, destino, 4 bytes por filtro): coeficientes e bypass, a tocar e na flash | por confirmar | Talvez: copiar um EQ com uma trama em vez de dez |
| 0x30 | **Escrita de biquad** (27 bytes) | sim | Já usamos |
| 0x31 | Versão de hardware/DSP (resposta 05 31 02 0B 0B) | sim | Já usamos |
| 0x34 | Entrada digital (TOSLINK/SPDIF) | sim | Já usamos |
| 0x35 | Aprender comando IR | sim | Já usamos |
| 0x37 | Ler os 12 bytes dos botões IV aprendidos | sim | Só para mostrar quais estão aprendidos |
| 0x38 | Consultar posição em flash de um endereço | não | Diagnóstico |
| 0x39 | Tamanho e endereço do filtro FIR (Dirac) de um canal. Só no DL | sim (Dirac) | Não |
| 0x3A | Gravar o filtro FIR (Dirac) de um canal. Só no DL | sim (Dirac) | Não |
| 0x3B | Verificar os parâmetros na flash | interno | Não |
| 0x3C | Escrever na flash, endereço de 24 bits | sim | Não |
| 0x3D | Ler a flash, endereço de 24 bits (configuração do Dirac em `0xC0000`) | sim | Talvez: mostrar os nomes das zonas e dos canais do Dirac |
| 0x3E | Interno | interno | Não |
| 0x3F | **Dirac on/off** (espera 300 ms) | sim | Já usamos |
| 0x40 | Estado da licença | sim (arranque) | Não |
| 0x41 | Põe global -0x7f00 e aplica | interno | Não |
| 0x42 | **Volume geral e do sub** | sim | Já usamos |
| 0x43 | Envia dados ao SHARC. Só no DL, por identificar | — | Não |
| 0x44 | Ler um pino de entrada (PORTE, bit 2). Só no DL, por identificar | — | Não |
| 0x45 | Leitura/op no SHARC | interno | Não |
| 0x46 | Leitura de 35 bytes, por identificar | — | Não |
| 0x49 | Por identificar; apaga e escreve flash | — | **Não enviar** |

## O compressor escondido (família COMP_)

Existe um compressor completo por saída, guardado em flash, que o plugin esconde da UI. Estrutura (saída 1, base 712; as outras somam 104 por saída):

| Parâmetro | Endereço | Exemplo (fábrica) |
|---|---|---|
| DGain_status | 712 | 2 = ligado, 1 = mute |
| COMP_status | 713 | 3 = desligado, 2 = ligado |
| DGain (ganho) | 714 | 0 dB |
| threshold | 715 | -30 dB |
| gain (makeup) | 716 | 0 dB |
| ratio | 717 | 4:1 |
| knee | 718 | 20 |
| atime (ataque) | 719 | 40 ms |
| rtime (release) | 720 | 100 ms |
| Delay | 721 | 0 |
| Meter | 722–724 | |
| polarity | 725 | 0 |

A nossa app já lê/escreve estes endereços (tem o painel de compressor, oculto por omissão). **Continua por provar se o SHARC aplica mesmo o compressor** — igual à nota que já está no doc do protocolo.

## Medidores que podemos mostrar (via cmd 0x14 / 0x05)

Além dos medidores de saída que já usamos:
- **Meter_In** (680–687): 8 medidores de entrada.
- **Meter_Comp** (688–699): 12 medidores de **redução de ganho do compressor**, um por saída. Úteis se expusermos o compressor.
- **Meter_Out** (700–711): 12 de saída.
- **Meter_DIRAC_In** (1960–1967) e **Meter_DIRAC_Out** (1968–1975): 8+8, entrada e saída do Dirac.

## Leitura de ganho e atraso do Dirac (corrigido na app)

A app enviava `06 A1 FF 00 00 08`, copiado de uma função do plugin (`getDiracGainDelay`) que o próprio plugin nunca chama. O firmware 2.11 só conhece comandos de `00` a `49` e responde `00`. A app mostrava por isso valores que só o nosso DSP falso inventava. A leitura foi retirada, e o DSP falso passou a recusar comandos que o firmware não tem.

## O que fica gravado em cada sessão do Dirac

Lido no código do `minidsp_dirac` (programa oficial) a 24/12/2026. **Por provar no DSP real.** Tudo o que está aqui é só leitura.

### No DSP

Cabeçalho de cada slot, com o comando de leitura normal `05 05 [end. alto] [end. baixo] [n]`. O slot 1 começa em `F000`, o 2 em `F100`, o 3 em `F200` e o 4 em `F300`:

O byte 0 diz o formato: `00` ou `FF` é slot vazio, e o programa oficial só aceita os formatos 1 e 16 (`0x10`).

| Conteúdo | Formato 1 | Formato 16 |
|---|---|---|
| Número de zonas, 1 byte | não tem (uma zona) | +1 |
| Índice da zona, 1 byte | não tem | +2 |
| Nome do projeto, terminado em zero (o programa lê 34 bytes) | +1 | +3 |
| Descrição, terminada em zero (lê 59 bytes) | a seguir | a seguir |
| Data de criação, 8 bytes, byte alto primeiro (unidade por confirmar) | a seguir | a seguir |

Por canal, no preset ativo (canal `c` de 0 a 7):

| Dado | Onde |
|---|---|
| Ganho, em dB (float) | endereço 1979 + 833 x c |
| Atraso, em amostras a 48 kHz (inteiro) | endereço 1982 + 833 x c |
| Outros três valores do canal, por identificar | 1977, 1978 e 1987 + 833 x c |
| Filtro FIR, até 640 coeficientes, e filtro IIR | `39 [c]` devolve o tamanho e o endereço |

O bloco do Dirac fica logo a seguir às 1976 palavras do preset: 8 canais x 833 = 6664 palavras, o mesmo número que o plugin usa (`DDRC_88_BM_DIRAC_BLOCK_SIZE`).

### No computador

As medições do microfone não vão para o DSP. Ficam no projeto do Dirac Live (`Dirac/projects/*.liveproject`), no formato binário do Qt:

- resposta medida de cada canal em cada posição do microfone (2048 frequências de 1 Hz a 24 kHz, em dB);
- média por canal, já suavizada, e resposta ao impulso (9600 amostras a 48 kHz, cerca de 200 ms);
- grupos de canais, limites de frequência da correção e 15 pontos da curva-alvo por grupo.

O último bloco está cifrado pela Dirac e não foi aberto; será onde está o filtro calculado. As respostas ao impulso médias estão quase todas alinhadas no mesmo instante, por isso não servem para tirar atrasos entre altifalantes.

### Na app

- **Setup, Dirac Live**: nome, data e descrição da sessão de cada preset, lidos uma vez ao ligar (oito tramas `05`, duas por slot, 59 bytes cada).
- **Abrir um projeto do Dirac**: lê o `.liveproject` no browser e guarda só a média de cada canal, 121 pontos com 1/6 de oitava. A curva aparece fina, por trás dos filtros do altifalante que esse canal alimenta, com a mediana da zona útil nos 0 dB. As outras páginas recebem-na pela nota `mea`.

## Porque é que o Dirac Live só vê o DSP pelo plugin

Lido no `minidsp_dirac` e no código do plugin a 24/12/2026.

- O Dirac Live não fala USB com o DSP. Procura aparelhos na rede, por UPnP/SSDP (`239.255.255.250`), e fala com eles por gRPC.
- O C-DSP não tem rede. O `add/minidsp_dirac`, que vem dentro do plugin, faz de ponte: abre o DSP por USB, anuncia-se na rede e traduz os pedidos.
- O botão do plugin faz isto: fecha a ligação dele ao DSP, espera 2 s, arranca o `minidsp_dirac` e abre a aplicação DiracLive.
- A ponte abre o USB em modo exclusivo (`IOHIDDeviceOpen` com a opção `SeizeDevice`). Só um programa de cada vez pode ter o DSP, e por isso o plugin fica desligado. O mesmo vale para o `dsp_lab.py real` e para o ESP32.
- Abrir o Dirac Live sozinho não arranca a ponte, logo não há nada na rede para ele encontrar.
- Deve bastar arrancar a ponte à mão, com o DSP ligado e o plugin fechado, e abrir o Dirac Live a seguir. Por testar.

## Comandos a evitar

- **`11` e `24`**: substituem o programa do SHARC. Um envio a meio deixa o DSP sem programa válido.
- **`3A`, `3C`, `06`, `49`**: escrevem diretamente na flash.
- **`01`, `02`, `20`**: falam com outros chips e com o barramento da placa.
- **`03`**: reinicia o DSP e corta o som.

## Limites desta análise

- Tudo estático, nada testado no hardware.
- O programa do SHARC (`minidsp.bin`) foi identificado e medido, não estudado. É lá que se saberia se o compressor funciona, e o teste em bancada responde a isso mais depressa: ligar o compressor de uma saída com o threshold baixo e ver os medidores 688 a 699.
