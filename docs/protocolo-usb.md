# Protocolo USB do C-DSP 8x12 DL (para a app web no Tesla)

Origem: análise estática do pacote oficial v1.14 (plugin Mac + firmware 2.11), em 23/12/2026. **Nada foi ainda testado no DSP real.**

## USB (descritor no firmware 2.11)
- VID `0x2752`, PID `0x0047`. Harmony DSP 8x12: PID `0x0048`.
- HID vendor-specific, relatórios de 64 bytes, sem report ID. Endpoints de interrupção `0x81` (IN) e `0x01` (OUT), intervalo 1 ms.
- `bMaxPacketSize0 = 8`: não é High Speed. Compatível em princípio com o host USB do ESP32-S3 (Full Speed).
- O plugin aceita hardware ID 11 ou 25 e DSP version 97, 98 ou 255. A configuração de origem do DL traz a versão **98**. O minidsp-rs só reconhece 11/97.

## Trama
`[tamanho] [comando] [dados...] [checksum]`
- Tamanho = bytes incluindo o próprio, sem o checksum. Checksum = soma dos bytes anteriores & 0xFF.

| Função | Bytes (sem checksum) | Origem |
|---|---|---|
| Volume geral | `03 42 vv`, vv = -2 x dB (0 = 0 dB, 40 = -20 dB) | plugin |
| Volume geral + sub | `04 42 vv ss`, ss = (12 - dB) x 2. **0 dB = 24, e 0 = +12 dB.** Sub de -72 a +12 dB | plugin |
| Mute | `03 17 00/01` | plugin |
| Preset | `04 25 pp rr`, pp = 0 a 3, rr = reset | plugin |
| Entrada digital | `03 34 ss`, 0 = TOSLINK, 1 = SPDIF segundo o minidsp-rs | plugin + minidsp-rs |
| Dirac on/off | `03 3F xx`, valores por confirmar no DSP | plugin |
| Ler volume e mute | `05 05 FF DA 02` | plugin |
| Ler preset, fonte, volume, mute | `05 05 FF D8 04` | minidsp-rs |
| Ler volume do sub | `05 05 FF E9 01`, dB = 12 - valor/2 | plugin |
| Canais do sub e modo do botão | endereço `FFE7`, 2 bytes LE: bits 0 a 11 = saídas 1 a 12, bit 15 = botão em modo sub. Escrita `06 04 FF E7 lo hi` | plugin |
| Atraso REM out | `FF80`, uint16 LE = (segundos - 1) x 10, mínimo 4 s | plugin |
| Atraso para desligar | `FF86`, uint16 LE = segundos x 10 | plugin |
| Ganho e atraso do Dirac | **Não funciona no firmware 2.11**: `06 A1 FF 00 00 08` está no plugin, numa função que ele nunca chama, e o firmware só conhece comandos de `00` a `49` | plugin + firmware |
| Aprender IR | `04 35 nn 01`: 1 mute, 2 vol+, 3 vol-, 4 e 5 fontes, 7 a 10 presets, 12 Dirac | plugin |

### Escritas de parâmetros (lidas no plugin, não testadas no DSP)
Endereço em 3 bytes: `80 hi lo`. Valores em little-endian.
- Inteiro (status, delay em amostras a 48 kHz, polaridade): `09 13 80 hi lo` + int32.
- Real (ganhos em dB, compressor): `09 13 80 hi lo` + float32.
- Biquad: `1B 30 80 hi lo 00 00` + 5 float32 (b0, b1, b2, -a1, -a2). Os 4 biquads do crossover estão de 5 em 5 endereços.
- Bypass de filtro: `05 19 80 hi lo` desliga, `05 19 00 hi lo` liga.
- Compressor: status 2 ligado, 3 desligado. O plugin tem um painel escondido que escreve threshold (-90 a 0 dB), ratio (1 a 50), attack (15 a 100 ms) e release (15 a 1000 ms). Medidores em 688 a 699. Por testar se o DSP o executa.
- Atraso máximo 20 ms.
- Ler medidores: `05 14 hi lo n`, resposta com n float32.
- O Bessel 12 do plugin usa alpha = sin(w x raiz(3)/2). A app reproduz isso para dar os mesmos coeficientes.

### App web
"DSP control" (artefacto de 23/12/2026, em inglês; antes "Comando do DSP"): um só ficheiro HTML, a servir pelo ESP32. Liga por WebSocket a `ws://<ESP32>/ws` e envia as tramas em lotes numerados (`FC`, ver `acesso-online.md`). Exportação .xml igual à do plugin nos 896 parâmetros do ficheiro do João.

## Endereços (configuração de origem do DL)
**Diferentes dos do "C-DSP 8x12 v2" do minidsp-rs: 0 de 252 nomes comuns têm o mesmo endereço. Não usar o mapa do v2.**

Para a saída n (1 a 12), somar 104 x (n-1):

| Parâmetro | Saída 1 |
|---|---|
| Mute (status) | 712 |
| Ganho | 714 |
| Delay | 721 |
| Polaridade | 725 |
| PEQ_n_1 a PEQ_n_10 | 726 a 771 (passo 5). **Ordem inversa no ecrã: EQ1 do plugin = PEQ_n_10** |
| Crossover (2 blocos) | 776 e 796 |

Medidores: entradas 680 a 687, saídas 700 a 711. Mixer de saída: ganhos 488 a 583.

Confirmado com o .xml exportado pelo João (plugin 1.14, 23/12/2026): os endereços de ganho, delay, polaridade, PEQ e crossover das 12 saídas batem certo com esta tabela. Status 2 = ligado, 1 = mute. O ficheiro tem timestamp 0, por isso não prova que tenha sido lido do DSP.

## Configuração de fábrica (.xml limpo enviado pelo João, 23/12/2026)
- As 12 saídas abertas a 0 dB, sem crossover, EQ nem atraso.
- Routing: entradas 1 a 8 para os canais 1 a 8, e ainda 7 para o 1 e 8 para o 2. Mixer: canal 1 a 8 para a saída 1 a 8.
- Compressores desligados (-30 dB, 4:1, knee 20, 40 / 100 ms).
- **No carro, dava gama completa aos tweeters (saídas 1 e 2).**

## Canais no .xml exportado
| Saída | Nome | Ganho | Delay (ms) | Filtros ativos | Polaridade |
|---|---|---|---|---|---|
| 1 / 2 | Tw L / R | -5 | 5,56 / 4,12 | HP 2000 LR12, +2 dB a 8 kHz, shelf +3 dB a 6,3 kHz | normal |
| 3 / 4 | Mid L / R | 0 | 5,33 / 3,96 | HP 315 LR24, LP 2000 LR12 | normal |
| 5 / 6 | Wf L / R | -7 | 4,69 / 3,52 | HP 80 LR24 (na entrada), LP 315 LR24 | L invertida, R normal |
| 7 / 8 | RF L / R | -14 / -9 | 12,00 | HP 200 LR24 (na entrada), LP 5000 LR48 | R invertida (diferença L-R) |
| 10 | Back S | -13,4 | 0 | LP 80 LR24, +5 dB a 40 Hz | invertida |
| 9, 11, 12 | | | | em mute | |

`BM_DGain` é o envio de cada entrada para a soma Bass Mgt, não um mute da entrada. As entradas 3 e 4 só não vão para o sub: **o rear fill toca** (corrigido a 23/12/2026, depois de ver o plugin).

O plugin liga pares em separado: EQ, crossover, passa-alto e passa-baixo de entrada. O rear fill tem o crossover ligado mas o EQ não.

**Antes de carregar no carro:** o manual do TS-T01RSII dá os 50 W nominais para corte a 5000 Hz ou acima, a 12 dB/oct. Este ficheiro corta a 2000 Hz.

## Rede (WI-DG)
O manual diz que o campo IP é "Reserved for future use", mas o plugin 1.14 tem o código: liga por TCP à porta 5333 do IP escrito no campo e escuta UDP na 3999 para a descoberta. Sem IP, usa 127.0.0.1, onde corre o programa auxiliar que fala com o USB.

### O plugin nunca fala USB diretamente (confirmado a 23/12/2026)
- Ao arrancar, o plugin lança um programa auxiliar: `Contents/Resources/add/MiniDSP.app/Contents/MacOS/MiniDsp` (41 KB; há variantes `MiniDSP_47` e `MiniDSP_48`).
- Esse auxiliar escuta em TCP 5333 e passa as tramas de e para o USB HID ("TCP to USB", "USB to TCP" nas mensagens do binário). Se a porta estiver ocupada, diz "Port 5333 is in use".
- O plugin escreve no socket as mesmas tramas que iriam por USB (`[tamanho][comando][dados][checksum]`).
- O auxiliar só abre a porta 5333 (em 127.0.0.1) quando vê o DSP no USB, aceita uma ligação de cada vez e trata cada receção TCP como um relatório de 64 bytes: **uma trama por envio**. Fecha-se quando o cliente desliga.
- Por TCP as respostas vêm **sem checksum**: o primeiro byte é o tamanho incluindo o próprio; `00`, `01` e `FF` são respostas de um só byte (`01` = ok).
- Arranque do plugin: `05 FFA1 x1` (versão DSP, 98), `31 01` (resposta `05 31 maior menor hwid`, hwid 11), `05 FFC8 x16` (4 carimbos de tempo, big-endian), fonte, `FFD8`, `FFFE` (id da placa), `FFE5`, `FFE0`, `FFDA`. Se o carimbo do preset for igual ao do .xml local, considera-se sincronizado.
- Escrita do carimbo: `08 04 FF (C8 + 4 x slot)` + 4 bytes big-endian. O plugin gera um novo na primeira alteração depois de ligar.
- A app faz o mesmo desde 24/12/2026: se o carimbo e a afinação local coincidem, fica logo em direto; se não, pergunta uma vez se envia o preset. O carimbo não deteta alterações feitas por comando ou por outra app que não o escreva.
- Resposta a uma troca de preset com reset: `02 AB`.
- Banco de testes: `dsp_lab.py` na pasta `dsp-lab`, dentro da pasta do plugin no Mac do João (24/12/2026). Faz de DSP falso ou de ponte para o DSP real, e grava as tramas em `logs/`. Às 00:27 de 24/12/2026 o plugin oficial ligou-se ao DSP falso e seguiu o arranque previsto (`FFA1`, `31 01`, `FFC8`, `FFD9`, `FFD8`, `FFFE`), mas parou em `02 40` (informação do dispositivo e ativação), a que o DSP falso não responde de propósito. O `02 40` pergunta o estado da licença; a chave fica na memória OTP do aparelho e não vem no ficheiro de firmware. O menu "Activate Bass Management" parece herdado do DDRC-88A, onde é um extra; no C-DSP 8x12 DL o bass management vem incluído. Por isso o DSP falso, e só ele, responde "ativado" (`04 40 00 B1`) desde 24/12/2026; se houver resposta real gravada, usa essa. Testado: o plugin aceita e continua.
- **Synchronize Config** (registado do plugin em 24/12/2026): `25 pp 00`; `09 12 04 87 07 13 0F 00 00` (cabeçalho); blocos `3F 12` + 61 bytes, com os 1976 valores do preset por ordem de endereço, 4 bytes little-endian cada; `03 07 01`; `06 06 02 05 01 E3` e blocos `06 82` com os filtros em bypass, 3 bytes cada; `03 07 02`. Respostas (verificadas a correr o código do plugin contra o `dsp_lab.py`, três syncs seguidos, em 24/12/2026): `07 01` → `01`; `07 02` → `02 02`, que o liberta para enviar mais; depois lê `FFA3` (tem de ser um valor baixo, 0 serve), escreve o carimbo e envia `25 pp 01`, a que o DSP responde `02 AB`. Sem o `02 02` no sítio certo, o plugin não volta a enviar nada. `02 AA` é a resposta ao comando de reinício (`02 03`). Uma resposta de estado colada a um `01` na mesma leitura TCP é ignorada pelo plugin.
- **Mesma afinação no plugin e na app (24/12/2026, 01:18): 1892 de 1892 valores iguais byte a byte**, com ganhos, atrasos, EQ, crossovers e routing preenchidos, e os 160 filtros em bypass também iguais. Os 84 valores que só o plugin envia são medidores. O plugin acaba o sync sem prender e fica a ler medidores. Falta só o DSP real.
- **Primeira comparação, com o ficheiro de fábrica:** com o ficheiro de fábrica na app, 1870 de 1892 valores iguais byte a byte. As outras 22 são ligações de routing (`BM_Mixer_*_status`), porque o Config 1 do plugin no Mac tem outro routing.
- **O plugin não lê a afinação do DSP** (manual, 7.3.1; opção `support_para_read_back` desligada no código). O que se muda na app não aparece no plugin; a passagem faz-se por .xml.
- Consequência: dá para testar sem ESP32. Um programa no Mac pode fazer de DSP falso na porta 5333, ou fazer de ponte entre a app web (WebSocket) e o auxiliar oficial com o DSP real ligado por USB. Por testar.

## Ler o preset de volta do DSP (24/12/2026)
O manual diz que não dá, e o plugin não o faz (`support_para_read_back` desligado), mas o firmware 2.11 do microcontrolador (PIC32, `upgrade2.hex`, desmontado) tem o comando:
- **`08 [secção] [n]`**: lê `n` bytes (máx. 59) da secção guardada em flash para o preset em uso. Bit 7 da secção a 0 recomeça do início; a 1 continua. Resposta: `[n+5] 08 [endereço flash, 3 bytes] [dados]`.
- **Secção 1**: 7 bytes de cabeçalho e depois os 1976 valores por ordem de endereço, 4 bytes cada (posição = 7 + 4 x endereço; é a mesma conta que o firmware faz ao gravar).
- **Secção 2**: `05 [tamanho, 2 bytes]` e uma entrada de 3 bytes por filtro: `[n.º de biquads | 0x80 se em bypass] [endereço hi lo]`.
- As escritas em direto também ficam em flash: `13` grava o valor, e `19` muda o bit de bypass na secção 2. Com o primeiro byte do endereço a `80` (o que o plugin envia), a flash é sempre o estado atual.
- **Duas memórias, escolhidas no primeiro byte do endereço das escritas `13` e `30`** (função em 0x9D01B51C do firmware): `80` escreve no DSP e na flash; **`A0` (bit 0x20) só no DSP, a tocar, sem gravar; `C0` (bit 0x40) só na flash, sem mexer no que toca.** O bypass (`19`) não tem esta escolha: grava sempre nas duas.
- `05` lê de `0xFF0000 + endereço`; `14` pede ao SHARC valores por endereço, sem filtro no microcontrolador.
- A app lê as duas secções ao ligar e a cada troca de preset (145 tramas), e reconstrói frequência, Q, ganho e tipo a partir dos coeficientes. Testes: 80 000 filtros aleatórios com coeficientes exatos; a imagem que o plugin oficial escreveu volta com os 160 filtros certos. Nomes dos canais não estão no DSP. Uma banda de EQ a 0 dB fica gravada como "sem filtro", sem frequência (a app guarda-a nas notas, ver abaixo).
- **Por provar no DSP real.** Se a leitura falhar ou não parecer um preset, a app volta ao modo antigo (pergunta se envia).
- **Várias páginas no mesmo DSP.** Requisito para o firmware do ESP32: **cada trama de escrita recebida de um cliente é reenviada aos outros clientes WebSocket com o byte `FE` à frente** (as respostas do DSP nunca começam por `FE`). A app aplica essa escrita à imagem do DSP que tem e refaz as definições, sem voltar a ler: a outra página acompanha em cerca de 130 ms. O `dsp_lab.py` já o faz, também para as escritas do plugin.
- Sem esse reenvio continua a funcionar, mais devagar (cerca de 0,8 s): quem altera escreve um carimbo novo em `FFC8` 0,3 s depois de parar; as outras leem `FFC8`, `FFE9`, `FFE0` e `FFE7` uma vez por segundo e, se o carimbo mudou, voltam a ler o preset.
- **O comando `08` tem uma só posição de leitura no DSP.** Duas páginas a ler ao mesmo tempo atropelam-se. A app deteta-o pelo endereço flash de cada resposta e recomeça após uma espera aleatória (testado com 3 páginas). Alternativa melhor no ESP32: ser ele a ler o preset e a servi-lo aos clientes.
- A app nunca propõe sozinha enviar o preset local: o DSP é a verdade. Se não conseguir ler, mostra `Go live` e continua a tentar; só envia se o utilizador carregar.
- **Notas entre páginas (segundo requisito do ESP32):** uma mensagem WebSocket binária que começa por `FD` não vai para o DSP. A ponte guarda a última de cada tipo (campo `k` do JSON que se segue), reenvia-a a **todos** os clientes, incluindo quem a enviou (assim todos as veem pela mesma ordem), e entrega as guardadas a quem se liga. O ESP32 deve guardá-las em memória não volátil; se as perder, as páginas ligadas voltam a enviá-las.
  - `lis`: preset, saídas em solo, saídas a ouvir sem EQ.
  - `set`: definições comuns: `hold`, `nap`, `cap`, `guard` e `t` (ver `acesso-online.md`).
  - `m0` a `m3`, uma por preset: nome do preset; por entrada, nome e ligações de par; por saída, nome, tipo de altifalante, distância, ligações de par e a frequência/Q das bandas de EQ a 0 dB. Leva a hora da edição; ganha a mais recente.
  - `d0` a `d3`, uma por preset: a média das medições do projeto do Dirac Live, por canal, e a sessão a que pertence. Cada uma tem cerca de 4,5 kB: a ponte tem de aceitar mensagens WebSocket desse tamanho. Ganha a mais recente. Substituem a antiga `mea`.
  - `sav`: tramas que gravariam as alterações desta página. `f` = o que toca e ainda não está na flash (`C0`); `u` = o que desfaz um solo ou um "sem EQ" (`A0`); `p` = preset. **Esta nota não é guardada nem reenviada.** A ponte fica com as tramas, por endereço, e esquece cada uma quando esse endereço é gravado, quando o preset muda e quando perde o DSP.

## Ligação USB a pedido (requisitos para o ESP32; feito e testado no `dsp_lab.py` com DSP falso, 24/12/2026)
Pedido do João: USB ligado só enquanto há páginas abertas. O firmware do DSP dá uma boa razão para isso (ver "O USB ligado pode prender o DSP" em `analise-firmware.md`).
1. **Ligar com a primeira página.** Aceitar sempre o WebSocket e dizer se o DSP está lá (`FB {"dsp":…}`). O que uma página pedir antes de estar é deitado fora, sem fila. As páginas seguintes usam a mesma ligação.
2. **Enquanto está ligado, ler sempre.** Ter sempre uma leitura pendente no endpoint `0x81`, mesmo sem nada pedido. Nunca ficar ligado sem ler.
3. **Dar por perdido quem não responde.** Um telemóvel que se afasta não se despede. Ping de 5 em 5 s, e fora ao fim de 15 s sem resposta. Se o Wi-Fi cair, não há páginas.
4. **Esperar 10 s depois da última página**, para um recarregar da página não desligar nada.
5. **Antes de desligar, acabar o trabalho:** ler o preset em uso; se for o das tramas por gravar, enviar as `u`, depois as `f`, e se houve `f` escrever um carimbo novo. Se for outro, deitá-las fora. Apagar a nota `lis`.
   - As `f` são gravadas também **antes de alguém começar a ler o preset** (`08 01`) e quando chega uma página. Assim a flash é sempre o que toca, menos solo e "sem EQ".
6. **Desligar mesmo:** cortar a porta USB (`usb_host_lib_set_root_port_power(false)` no ESP-IDF), para o DSP ver o barramento suspenso. Parar de ler e deixar a porta viva é o pior caso.
7. **Juntar cada resposta à pergunta certa.** Uma pergunta de cada vez. O DSP também fala sem lhe perguntarem (botão, comando) e pode atrasar-se. Uma leitura repete o comando e o endereço; uma escrita só tem `00`, `01`, `FF` ou `02 xx`. Prazos: leitura 0,5 s, escrita 1 s, preset 2,5 s, Dirac 1,5 s (por medir no DSP real). Depois de um prazo falhado, perguntar `05 FFA1` antes de continuar, para deitar fora o que ainda venha.
8. Passar às páginas os relatórios inteiros, de 64 bytes: a resposta do `39` traz dados para lá do tamanho que anuncia.

Desligar por software não separa as massas: o cabo continua a ligar o ESP32 ao DSP. Se aparecer ruído de alternador, alimentar o ESP32 do mesmo ponto do DSP ou pôr um isolador USB (Full Speed).

## Gravação com atraso (24/12/2026, app e `dsp_lab.py`; por provar no DSP real)
- Cada alteração vai logo para o DSP com `A0` (só a tocar). Quando passam `hold` segundos sem alterações (10 por omissão, editável em Setup > Saving, 0 a 600), a app grava de uma vez com `C0` o que mudou em relação à flash, e escreve o carimbo. Com `hold` = 0 usa `80`, como o plugin.
- Estado no topo: `Live, not saved` enquanto há alterações por gravar; tocar nele ou em `Save now` grava logo. Também grava ao fechar ou esconder a página e antes de trocar de preset. Se a página que alterou perder a ligação, a ponte grava por ela, quando alguém for ler o preset ou antes de desligar o USB.
- Solo e "listen without EQ" passam a ser só `A0`: nunca chegam à flash, por isso já não é preciso desfazê-los antes de trocar de preset. Sem EQ = as bandas enviadas com ganho 0, não o bypass (o bypass gravaria).
- Limites: até gravar, uma alteração perde-se se o DSP ficar sem corrente ou se o preset mudar no botão ou no comando (a app avisa); mais de 40 valores diferentes de uma vez (carregar um .xml, copiar preset) são gravados logo.
- No `dsp_lab.py` o DSP falso tem as duas memórias (`ram` por cima da flash, limpa ao trocar de preset, sincronizar ou reiniciar) e o registo marca `[so a tocar, sem gravar]` e `[gravar]`.
- **Primeiro teste em bancada:** mudar um ganho, confirmar que se ouve, desligar a corrente antes dos 10 s e ver que voltou ao valor antigo; repetir esperando pelo `Live` e ver que ficou. Se `A0` ou `C0` não se portarem assim no DSP real, pôr `hold` a 0.

## O browser do Tesla não abre IP privados (confirmado no carro, 24/12/2026)
Com o carro no hotspot do telemóvel, um servidor num endereço 10.x dá "ligação recusada" e o pedido não chega lá, mesmo com um nome a apontar para ele. No telemóvel abre. O carro passa por um servidor na internet: ver `acesso-online.md`, que tem também as mensagens `F8`, `FB` e `FC`.

## Segurança
- Primeiros testes de escrita com os amplificadores desligados.
- Limite de volume no firmware do ESP32. Atenção: `vv = 0` é volume máximo.
- EQ, ganhos e crossovers só depois de confirmar os endereços por leitura e com o .xml exportado do DSP.
