# Análise do firmware do C-DSP 8x12 DL (v2.11, main board)

Feito a 24/12/2026 por desmontagem estática completa do `upgrade2.hex` (PIC32, MIPS32 LE) em capstone. **Nada testado no DSP real.** Ficheiro analisado: `firmware/firmware files/Device_Main_Board_v2_11_23Oct2020/upgrade2.hex` (502 KB Intel HEX → 177 KB em flash).

## Conclusão em três linhas

1. **Este chip (PIC32) não faz áudio.** É o gestor de USB, flash, cartão SD e do painel remoto. O áudio (crossovers, EQ, compressor, Dirac) corre no SHARC ADSP-21489, que este firmware só alimenta com parâmetros. O programa do SHARC **não está neste ficheiro** (os 177 KB são 91% código MIPS, sem blob de dados; sem assinaturas ADSP/SHARC). Para perceber os algoritmos de áudio era preciso o firmware do SHARC, que vem por outra via.
2. **Não há parâmetros de áudio escondidos na memória.** O mapa de parâmetros do plugin (os 896 itens do .xml) cobre **100%** das 1976 palavras guardadas em flash. Zero endereços por nomear. Ou seja: tudo o que o DSP guarda, o plugin já sabe nomear.
3. **A única funcionalidade de áudio "escondida" é o compressor** — existe no DSP e no mapa (família `COMP_`, 84 parâmetros, um compressor por saída), mas o plugin esconde-o na UI. A nossa app já o expõe, por isso isto confirma o instinto do João, mas não é novidade para a app.

O resto do que encontrei são comandos de **estado e utilitários** que o plugin não usa (ler o preset atual, estados de ligação, um pino de entrada, reiniciar), mais um **bug latente na nossa app** (leitura dos ganhos do Dirac). Detalhes abaixo.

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

**Não há verificação de gama de endereços.** Com a flag `0x40` (só a tocar), qualquer endereço de 16 bits chega ao SHARC. Se o SHARC tiver registos ou modos para lá do que o plugin usa, são alcançáveis — mas não dá para saber quais sem o firmware do SHARC. A região 0xFF00–0xFFFF é usada para estado e handshake (versão, Dirac, carga), não para parâmetros guardados.

## Tabela completa dos 43 comandos

Coluna "Plugin": **sim** = visto nas capturas ou documentado; **não** = não usado pelo plugin (candidato); **interno** = só serve a sincronização ou o painel remoto, não é funcionalidade de utilizador.

| Cmd | O que faz | Plugin | Útil para nós? |
|---|---|---|---|
| 0x01 | Escrita I2C a um chip da placa (dev 1) | não | Não. Baixo nível, arriscado |
| 0x02 | Leitura I2C do mesmo chip | não | Não |
| 0x03 | **Reiniciar/reset do DSP** (resposta 02 AA) | upgrade | Sim, utilitário (botão "reiniciar DSP") |
| 0x04 | Escrita em bloco para endereço (SHARC+flash) | sim | Já usamos (ex.: carimbo FFC8, FFE7, FF80/86) |
| 0x05 | **Leitura em bloco** de um endereço | sim | Já usamos (leitura principal) |
| 0x06 | Stream de config para flash (sincronização) | sim | Interno da sincronização |
| 0x07 | Marcador de fase da sincronização | sim | Interno |
| 0x08 | **Ler o preset guardado da flash** (read-back) | **não** | **Já é a base do nosso fetch.** O plugin nunca lê de volta |
| 0x0B | Operação de slot via SHARC+flash | interno | Não |
| 0x11/0x12 | Stream de parâmetros para flash (sincronização) | sim | Interno |
| 0x13 | **Escrita de parâmetro** (int/float) c/ flags 0x20/0x40 | sim | Já usamos |
| 0x14 | **Ler medidores** | sim | Já usamos |
| 0x17 | Mute geral | sim | Já usamos |
| 0x19 | Escrita de bypass de filtro | sim | Já usamos |
| 0x1F | Põe uma flag de modo (global -0x7fec) | não | Desconhecido; sem efeito visível |
| 0x20 | **Transação SPI em bruto** (chip select 0–15) | não | Não. Perigoso — fala direto com DAC/flash/SHARC |
| 0x24 | **Re-download de toda a config para o SHARC** | sim | Já implícito; podíamos usar como "forçar aplicar" |
| 0x25 | Trocar de preset (resposta 02 AB) | sim | Já usamos |
| 0x26 | **Ler o preset ativo atual** | **não** | **Sim — detetar trocas feitas no comando/IR** |
| 0x27 | Flag (-0x7efc) que agenda recarregar no loop | interno | Não |
| 0x28 | Escrita em lote da lista de bypass (sincronização) | sim | Interno |
| 0x30 | **Escrita de biquad** (27 bytes) | sim | Já usamos |
| 0x31 | Versão de hardware/DSP (resposta 05 31 02 0B 0B) | sim | Já usamos |
| 0x34 | Entrada digital (TOSLINK/SPDIF) | sim | Já usamos |
| 0x35 | Aprender comando IR | sim | Já usamos |
| 0x37 | **Ler bloco de 12 bytes de estado do SHARC** (0xA0000338) | não | Talvez — info/estado |
| 0x38 | Consultar posição em flash de um endereço | não | Diagnóstico |
| 0x39 | Ler SHARC + bloco de estado | não | Diagnóstico |
| 0x3A–0x3E | Internos do painel remoto / sincronização | interno | Não |
| 0x3F | **Dirac on/off** (espera 300 ms) | sim | Já usamos |
| 0x40 | **Handshake "DSP vivo"/estado de carga** | sim (arranque) | Sim — saúde da ligação |
| 0x41 | Põe global -0x7f00 e aplica | interno | Não |
| 0x42 | **Volume geral e do sub** | sim | Já usamos |
| 0x43 | Escrita no SHARC | interno | Não |
| 0x44 | **Ler um pino de entrada** (PORT 0xBF886110, bit 2) | não | Talvez — estado de hardware (deteção SD? jumper? REM?) |
| 0x45 | Leitura/op no SHARC | interno | Não |
| 0x46 | Escrita/cálculo no SHARC | interno | Não |
| 0x49 | Stream de coeficientes do Dirac (sincronização, 0xFF00) | sim | Interno |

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

## Bug latente na nossa app (verificar no DSP real)

Nas capturas, a app envia a leitura dos ganhos/atrasos do Dirac como `06 A1 FF 00 00 08` — ou seja, **byte de comando 0xA1**, que está fora da gama (< 0x4A). O firmware real responde a isso com um único `00` (erro). Só "funciona" contra o nosso DSP falso porque ele é tolerante. O plugin real, nas capturas, nunca enviou 0xA1: lê por `05` (cmd 0x05) ou por `06` com o sub-id no byte seguinte. **Antes de confiar na leitura do Dirac, corrigir a trama e testar no DSP real.** (Região do Dirac: 0xFF00.)

## Comandos a evitar

- **0x20** (SPI em bruto) e **0x01/0x02** (I2C): falam diretamente com chips da placa (DAC, flash, SHARC). Sem rede de segurança; podem bloquear ou corromper o aparelho. Não usar.
- **0x03** (reset) e **0x24** (re-download): seguros em si, mas interrompem o áudio; usar só com intenção.

## Limites desta análise

- Tudo estático, nada testado no hardware.
- O **programa do SHARC não está aqui** — é lá que vivem os algoritmos reais (como o compressor é implementado, se há limitador, gate, etc.). Se quisermos mesmo procurar funcionalidades de áudio por explorar, o passo seguinte é obter e desmontar o firmware do SHARC (ISA diferente, 48 bits), que não vem neste `upgrade2.hex`.
- Os comandos marcados "interno" servem a sincronização ou o painel remoto OLED; caracterizados ao de leve, não ao detalhe.

## Onde vive o Dirac e o programa do DSP (acrescentado a 24/12/2026, 04h)

- O firmware do PIC32 gere **secções guardadas numa flash externa**, com nomes internos `DSP.bin`, `Para.bin` e `Bypa.bin` (strings em 0x9D032368). Pela ordem: **secção 0 = `DSP.bin`, o programa do SHARC**; secção 1 = parâmetros (as 1976 palavras); secção 2 = lista de bypass. Há pelo menos uma secção 3, que tal como a 1 depende do preset (função 0x9D0255C8): **provavelmente os filtros do Dirac de cada preset**. Por confirmar.
- O algoritmo do Dirac corre portanto no SHARC, dentro do `DSP.bin`. O PIC32 só o guarda e o carrega no SHARC no arranque ("Downloading DSP settings file to the DSP"). No cartão SD o mesmo ficheiro chama-se `*.bin` (`INSTALL.BIN` é o de fábrica) e o firmware verifica se é "para esta placa".
- A versão com e sem Dirac deve diferir no `DSP.bin` (e na licença), não neste `upgrade2.hex`.
- **O comando `08` aceita a secção 0.** A função de leitura (0x9D02594C) só verifica `secção <= número de secções` (lido de `FFA3`; tamanhos em `FFA4`, 15 valores de 16 bits em páginas de 256 bytes). Ou seja, dá para **copiar o programa do SHARC do próprio aparelho**, só com leituras.
- `python3 dsp_lab.py dump` faz isso: lê `FFA3`, `FFA4` e todas as secções para a pasta `dump/`. Não escreve nada no DSP. As secções 1 a 3 saem do preset ativo.
- Escrita das secções: `11` = secção 0 (programa), `12` = secção 1, `06 nn` = secção nn. **Nunca enviar `11`**: reescreve o programa do SHARC.

## Comparação com a versão sem Dirac (1.7) — onde está mesmo o Dirac (24/12/2026)

O João mandou os dois pacotes: o DL v1.14 (com Dirac) e o C-DSP 8x12 v1.7 (sem Dirac). Comparei os dois firmwares da main board.

- **A palavra "Dirac" não aparece em nenhum dos dois firmwares.** Confirma: o algoritmo do Dirac **não está na main board** (no PIC32). Corre no SHARC.
- Os dois firmwares são quase iguais. A maioria das diferenças byte a byte é só relocação (o mesmo código em endereços ligeiramente diferentes, porque os tamanhos diferem). O DL tem ~2952 bytes de código a mais.
- **Os dois têm a mesma tabela de 74 comandos.** O DL tem **5 comandos que o 1.7 não implementa** (no 1.7 apontam para o handler de erro):
  - **0x3F — Dirac on/off** (o principal).
  - 0x39 — ler SHARC + bloco de estado.
  - 0x3A — leitura de estado.
  - 0x43 — escrita no SHARC.
  - 0x44 — ler um pino de entrada (0xBF886110, bit 2).
  Ou seja, no firmware o "Dirac" resume-se ao comando de ligar/desligar e a um pouco de plumbing de estado/IO. Não há matemática de áudio aqui.
- As strings **`DSP.bin`, `Para.bin`, `Bypa.bin`** (0x9D032368) **só existem no firmware DL**. É o código extra que o DL tem para gerir as sub-secções das definições — incluindo a dos filtros do Dirac.
- **Nenhum dos pacotes traz o programa do SHARC como ficheiro.** Só vêm os firmwares da main board (`upgrade2.hex`) e do painel remoto (`panel.cfg`/`panel2.cfg`). O programa do SHARC (`DSP.bin`) já vive dentro do aparelho; de fábrica entra por cartão SD como `INSTALL.BIN`, que não é distribuído.

### Resposta direta às perguntas

- **O algoritmo do Dirac vive no SHARC ADSP-21489**, dentro do programa `DSP.bin` que está no aparelho — não neste `upgrade2.hex`, não no plugin.
- **Os "memórias" do Dirac** (os filtros de correção que o Dirac Live calcula por medição) são uma **secção guardada por preset** na flash do aparelho, enviada para o SHARC. São geradas pela app Dirac Live no PC, não por este plugin.
- **Não era preciso o firmware sem Dirac para localizar isto**, mas serviu de confirmação limpa: a diferença entre os dois é pequena e só de controlo.
- **Para ir mais fundo** (ler mesmo o motor do Dirac e procurar funcionalidades de áudio por expor) o alvo é o `DSP.bin` do SHARC. Dá para o extrair do próprio aparelho do João, só com leituras, por `python3 dsp_lab.py dump` (lê a secção 0). Desmontar SHARC (ISA de 48 bits, VisualDSP) é um trabalho à parte e grande.
