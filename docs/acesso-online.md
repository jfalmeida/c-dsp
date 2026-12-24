# Acesso online

Estado em 24/12/2026: passo 1 feito e testado só no simulador local do Cloudflare. Falta medir no carro.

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
- Sem ESP32 ligado, a página é avisada e o que enviar perde-se. Nada fica em fila.

## Pôr o servidor a funcionar
1. Conta em cloudflare.com (o plano gratuito chega).
2. Workers & Pages, Create application, Import a repository, escolher `c-dsp`, Save and Deploy. As definições estão em `wrangler.jsonc`. A partir daí, cada push para `main` atualiza o servidor sozinho.
3. O endereço fica com a forma `c-dsp.NOME.workers.dev`.
4. Abrir a app no endereço local, Setup, Online access, "Local and online", escrever o endereço e escolher a password.
5. No Tesla, abrir o endereço e escrever a password uma vez.

Fazer o ponto 4 logo a seguir ao 2: o servidor aceita a password da primeira ponte que lhe aparece. Se alguém chegar antes, ou se a password se perder com o ESP32, apagar o Worker no Cloudflare e repetir. Trocar de ponte (do Mac para o ESP32) é escrever a mesma password na nova: a mais recente fica com o lugar.

## Protocolo entre a ponte e o servidor
- `GET /car` com `Authorization: Bearer <chave>`. Chave = PBKDF2-SHA256 da password (sem espaços nas pontas, NFC), 50 000 voltas, sal `c-dsp ` + endereço do servidor em minúsculas, 32 bytes em hexadecimal.
- Respostas: 101 entra, 403 password errada (voltar a tentar de minuto a minuto), 429 demasiadas erradas (5 em 15 minutos por endereço; páginas e pontes contam à parte).
- Mensagens binárias: 2 bytes com o número da página (big-endian), depois a mensagem da app tal e qual.
- Mensagens de texto do servidor: `{"pages":[números]}` sempre que muda, `{"key":"ok"}`. Da ponte: `{"key":"<chave nova>"}` para mudar a password, o que fecha todas as sessões.
- `ping` em texto de 8 em 8 s, o servidor responde `pong`. 20 s sem nada: desligar e voltar a ligar (espera de 1 a 30 s). As páginas fazem o mesmo de 5 em 5 s, e o servidor larga quem se cala.
- As páginas do servidor contam para o USB como as locais. Se a ligação ao servidor cair, deixam de contar.

## Mensagens novas entre a app e a ponte
- `FC` + 2 bytes com um número + tramas: um **lote**. A ponte corre-as de seguida, sem deixar entrar outra página, e responde uma vez: `FC`, o mesmo número e, por trama, 1 byte com o tamanho da resposta (0 = nenhuma) e a resposta. Só leituras. Uma resposta atrasada traz um número que já ninguém espera.
- `FB` + JSON: definições do acesso online, só pela página local. A ponte responde com o estado (`on`, `host`, `set`, `st`, `n`), nunca com a chave.

## Segurança
- Pela internet, por agora, **só se lê**: `05 08 14 31 38 39 3D`. Escritas, notas entre páginas e definições são recusadas na ponte. No passo 3 abre-se aos comandos que a app usa, com o limite de volume na ponte. `11` e `24` nunca.
- Sessão: cookie assinado, um ano, só para este site. Outro site não consegue usá-lo (o servidor confirma a origem).
- `tunnel.json` (na pasta do `dsp_lab.py`) tem a chave e está fora do repositório.

## Limites do plano gratuito
100 000 pedidos por dia, e 20 mensagens recebidas contam como um. A app de hoje faz 21 pedidos por segundo por página, com as respostas 42 mensagens: gastava o dia em 13 horas. Com o ESP32 a enviar o estado 5 vezes por segundo passa das 100.

## Plano
1. Feito: servidor, ligação para fora no `dsp_lab.py`, opção no Setup, página de medição.
2. Medir no Tesla, com o Mac no hotspot. Avançar se metade das respostas vier em menos de 200 ms e 95% em menos de 600 ms. Os números ficam em `medidas.jsonl`.
3. App: ler por lotes (preset: 144 tramas; filtros do Dirac: 528 no DSP falso), a ponte a ler medidores e estado e a enviá-los a todos, a rampa de volume na ponte, "DSP offline" com os controlos parados.
4. Teste completo em andamento.
5. Firmware do ESP32, com este protocolo e as regras de `protocolo-usb.md`. A primeira configuração do Wi-Fi do hotspot faz-se também no Setup.
