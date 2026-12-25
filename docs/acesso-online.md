# Acesso online

Estado em 25/12/2026: funciona no Cloudflare verdadeiro, com o Mac (`dsp_lab.py`, DSP falso) a fazer de ESP32. Medido no telemóvel do João, com 60 mensagens: 64 ms típico, 95% até 70 ms, pior 133 ms, nenhuma perdida, preset inteiro em 110 ms. Falta medir no Tesla e o DSP real.

## Porquê
- Testes do João no Tesla, com o carro no hotspot do telemóvel (Android) e um servidor no telemóvel: em `10.194.176.186:8080` dá `ERR_CONNECTION_REFUSED` e o pedido não chega ao servidor. Com `10.194.176.186.nip.io`, igual. No telemóvel abre. Conclusão: o Tesla bloqueia a gama 10.x mesmo com nome.
- `198.18.0.1:8080` dá timeout, não "recusada". Não prova que funcione, porque não havia lá ninguém.
- O TslaMirror (duplica o telemóvel no ecrã do Tesla) diz que o browser deixou de abrir o IP não privado que usava no telemóvel (100.99.9.9) e manda usar um endereço HTTPS com nome. Um plano B com o Tesla no Wi-Fi do ESP32 precisaria provavelmente de domínio e certificado, não só de outra gama de IP.

## Como funciona
```
browser do Tesla --https/wss--> servidor (Cloudflare) <--wss-- ESP32 ou dsp_lab.py --USB--> C-DSP
```
- O ESP32 liga-se para fora e fica ligado. Não há portas a abrir, e só ele precisa do hotspot.
- **Local e online ao mesmo tempo.** No Setup, "Online access": "Local only" ou "Local and online". O endereço local funciona sempre.
- **Uma só password, definida na app** pela página local. O ESP32 guarda uma chave feita a partir dela, nunca a password. Não há nada para preencher no Cloudflare.
- O servidor (`server/worker.js`) só trata de quem entra, conta páginas e passa mensagens. As regras do DSP ficam todas no ESP32, para a app se portar da mesma forma nos dois caminhos.
- Sem ESP32 ou sem DSP, a página diz "Car offline" ou "DSP offline", recusa alterações e diz porquê. Nada fica em fila. Quando volta, lê o que está no DSP. Na rede local é igual ("DSP offline").
- Endereços: `/` a app, `/signin` a password, `/test` a página que mede a ligação.

## Pôr o servidor a funcionar
1. Conta em cloudflare.com (o plano gratuito chega).
2. Workers & Pages, Create application, Import a repository, escolher `c-dsp`, Save and Deploy. As definições estão em `wrangler.jsonc`. A partir daí, cada push para `main` atualiza o servidor sozinho.
3. O endereço fica com a forma `c-dsp.NOME.workers.dev`.
4. Abrir a app no endereço local, Setup, Online access, "Local and online", escrever o endereço e escolher a password.
5. No Tesla, abrir o endereço e escrever a password uma vez.

Fazer o ponto 4 logo a seguir ao 2: o servidor aceita a password da primeira ponte que lhe aparece. Se alguém chegar antes, ou se a password se perder com o ESP32, apagar o Worker no Cloudflare e repetir. Trocar de ponte (do Mac para o ESP32) é escrever a mesma password na nova: a mais recente fica com o lugar.

## Domínio próprio
No Cloudflare, na mesma conta do domínio: o Worker > Settings > Domains & Routes > Add > Custom Domain. Depois, no Setup da app, trocar o endereço e escrever a mesma password (ou outra). A chave depende do endereço, por isso a ponte vai ao endereço antigo com a chave antiga, entrega a nova e passa para o novo. O endereço antigo tem de estar ligado nesse momento, e depois disso a password deixa de servir lá.

## Protocolo entre a ponte e o servidor
- `GET /car` com `Authorization: Bearer <chave>`. Chave = PBKDF2-SHA256 da password (sem espaços nas pontas, NFC), 50 000 voltas, sal `c-dsp ` + endereço do servidor em minúsculas, 32 bytes em hexadecimal.
- Respostas: 101 entra, 403 password errada (voltar a tentar de minuto a minuto), 429 demasiadas erradas (5 em 15 minutos por endereço; páginas e pontes contam à parte; repetir a mesma errada não conta).
- **Duas pontes:** a mais recente fica com o lugar e a outra é desligada com o código 4000. Essa volta a tentar de 30 em 30 s com `X-Polite: 1`, e o servidor responde 409 enquanto a outra estiver viva. Assim não andam a tirar o lugar uma à outra.
- Mensagens binárias: 2 bytes com o número da página (big-endian), depois a mensagem da app tal e qual.
- Mensagens de texto do servidor: `{"pages":[números]}` sempre que muda, `{"key":"ok"}`. Da ponte: `{"key":"<chave nova>"}` para mudar a password, o que fecha todas as sessões.
- `ping` em texto de 8 em 8 s, o servidor responde `pong`. 20 s sem nada: desligar e voltar a ligar (espera de 1 a 30 s). As páginas fazem o mesmo de 5 em 5 s, e o servidor larga quem se cala.
- As páginas do servidor contam para o USB como as locais. Se a ligação ao servidor cair, deixam de contar.

## Mensagens entre a app e a ponte
Iguais na rede local e pelo servidor. O primeiro byte diz o que é; abaixo de `F0` é o tamanho de uma trama solta.
- `FC` + 2 bytes com um número + **1 byte com o preset** (0 a 3; `FF` = qualquer) + tramas: um **lote**, leituras e escritas. A app manda tudo o que tem à espera num só lote e pode ter dois a caminho, mais um terceiro só para as perguntas periódicas. A ponte corre-o de seguida, sem deixar entrar outra página, e responde **sempre**, uma vez: `FC`, o mesmo número e, por trama, 1 byte com o tamanho da resposta (0 = nenhuma) e a resposta. Se o DSP falhar três seguidas, o resto não é tentado e vai a 0.
  - **O preset protege as escritas.** Antes de `13`, `30`, `19` e dos carimbos, a ponte lê `FFD8`. Se o DSP estiver noutro preset (botão, comando), não escreve e responde com um byte, `FE`.
  - Com 160 ms de atraso, ler um preset demora 0,2 s (antes, trama a trama, 23 s) e abrir a app 1,3 s.
  - Escrita sem resposta: ninguém sabe o que ficou no DSP. A ponte manda `07 02` nas cópias e as páginas voltam a ler. Lote sem resposta em 8 s: a app dá a ligação por perdida.
  - Um valor novo toma o lugar de um mais antigo da mesma coisa que ainda não saiu.
- `F8 de para` (meios dB abaixo do máximo, como no comando `42`): **volume**. A ponte desce de uma vez e sobe 1,5 dB a cada 90 ms. É ela que sobe, não a página: uma ligação lenta ou cortada não dá saltos. Se o volume não estiver onde a página pensa, não mexe e responde `F8 0 volume`. Rodar o botão a meio da subida para-a. Resposta normal: `F8 1 para`.
- `04 42 FF ss`: só o subwoofer. A ponte põe no lugar do `FF` o volume que o DSP tem nesse momento.
- `FE` + uma ou mais tramas: cópia do que outra página, ou a ponte, escreveu.
- `FD` + JSON: notas entre páginas (ver `protocolo-usb.md`).
- `FB` + JSON: estado e definições da ponte. Todas as páginas recebem `{"dsp":true|false,"ro":…}`; as locais também entram com o DSP desligado. Página local: mais `on`, `host`, `set`, `st`, `n`; muda com `{"on","url","pw"}`; nunca leva a chave. Página pelo servidor: não pode mudar nada, só enviar medições (`res`).

## Regras das páginas
- Sem DSP ou sem ligação, os comandos ficam bloqueados. Também enquanto a página lê o preset.
- Uma página escondida desliga-se ao fim de 30 s e volta a ligar-se quando aparece. O DSP não fica com o USB ligado por causa de um telemóvel no bolso.
- Uma página visível em que ninguém toca durante 2 minutos larga o DSP ("Paused") e volta ao primeiro toque. O tempo muda-se em Setup > Pause (0 = nunca) e é comum a todas (nota `set`, campo `nap`). Se houver alterações por gravar, grava-as primeiro. Não acontece com um solo ou "sem EQ" ligado, porque esses acabam quando a página sai.
- Sem mexer durante 5 minutos, as perguntas periódicas pelo servidor passam a uma por segundo.
- Mudar para um preset que este browser nunca leu: sem som até o ler, e pergunta antes de tocar se um tweeter estiver sem proteção.
- Definições comuns a todas as páginas, na nota `set`: `hold`, `nap`, `cap` (volume máximo), `guard` (corte mínimo dos tweeters) e `t`, a hora da mudança. Ganha a mais recente; se a ponte a perder, uma página que a tenha volta a enviá-la.
- Undo só desfaz o que esta página fez.

## Segurança
- A ponte só deixa passar para o DSP os comandos que a app usa: `05 08 14 31 38 39 3D`, `13 17 19 25 30 34 35 3F 42`, e `04` só para `FFE7`, `FF80`, `FF86` (6 bytes) e os quatro carimbos (8 bytes). `11` e `24` nunca.
- Volume limitado também na ponte (`--cap`), não só na app.
- Sessão: cookie assinado, um ano, só para este site. "Sign out of this browser" no Setup apaga-o; mudar a password fecha todas. Outro site não consegue usá-lo (o servidor confirma a origem).
- `tunnel.json` (na pasta do `dsp_lab.py`) tem a chave e está fora do repositório.

## Limites do plano gratuito
100 000 pedidos por dia, e 20 mensagens recebidas contam como um. Uma página aberta envia no máximo um lote a cada 120 ms, e com a resposta são duas mensagens: gasta o dia em pelo menos 33 horas. Com a página escondida não envia nada.

## Falta
1. Medir no Tesla (`/test`). O Mac pode ficar em casa. Objetivo: metade das respostas em menos de 200 ms e 95% em menos de 600 ms. Os números ficam em `medidas.jsonl`.
2. Teste em andamento, com cortes de rede.
3. Firmware do ESP32, com este protocolo e as regras de `protocolo-usb.md`. A primeira configuração do Wi-Fi do hotspot faz-se também no Setup, e tem de funcionar com o DSP desligado.
