# 🧹 Zelador

O Zelador vigia seus repositórios no GitHub: quando o CI quebra, ele explica em
português o que quebrou e já abre um rascunho do conserto.

Feito para o Fly.io Hack-mas 2026. Roda num [Sprite](https://docs.fly.io/sprites/)
e fala com o GitHub só pelo **conector GitHub da Fly**: a chave fica no gateway
da Fly, nunca dentro do Sprite.

## Como funciona

```
GitHub Actions falha
   │  webhook workflow_run (assinado com HMAC-SHA256)
   ▼
Sprite: zelador serve  ──►  confere a assinatura, filtra, responde 202 na hora
   │  (fila, thread de trabalho)
   ▼
Gateway da Fly (conector GitHub)  ──►  jobs com falha, logs, tarball do commit
   ▼
Claude Code no Sprite (claude -p, só ferramentas de arquivo)
   │  causa raiz + explicação em PT-BR + edição dos arquivos, se tiver confiança
   ▼
Gateway da Fly  ──►  blobs, árvore, commit, branch zelador/run-<id>, draft PR
                     (confiança baixa: abre uma issue com a análise)
   ▼
Aviso no celular (ntfy) com o resumo e o link
```

Detalhes que importam:

- **Segurança do webhook:** confere `X-Hub-Signature-256` em tempo constante,
  ignora entregas repetidas (`X-GitHub-Delivery`) e runs já tratadas.
- **Sem loop:** falhas em branches `zelador/*` são ignoradas.
- **Contra prompt injection:** o Claude Code roda sem Bash e sem acesso à web
  (`--tools Read,Grep,Glob,Edit,Write`). Um log malicioso não consegue rodar
  comandos nem mandar dados para fora. O texto do log é tratado como dado.
- **Nunca chuta:** só abre PR com confiança ≥ 70%, até 8 arquivos e branch do
  próprio repositório (não de fork). Fora disso, abre issue.
- **Modo seguro:** `ZELADOR_DRY_RUN=1` (padrão) só grava o relatório em
  `~/zelador-data/relatorios/` e não escreve nada no GitHub.
- **Sem dependências:** Python 3 da biblioteca padrão.

## Colocar no ar

### 1. Conta e Sprite (no seu computador)

```bash
# instalar o flyctl (v0.5.34 ou mais novo): https://fly.io/docs/flyctl/install/
fly auth login
fly sprites create -o SUA-ORG zelador --skip-console
```

### 2. Conector GitHub (no painel da Fly)

Organization → Connectors → Add connection → GitHub. Aprove no GitHub com os
escopos `repo` (e `admin:repo_hook` se quiser que o Zelador cadastre o próprio
webhook). Em **Sprite access**, libere o prefixo de nome `zelador` e salve.

Confira:

```bash
fly sprites connectors find github -s zelador -o SUA-ORG
```

### 3. Claude Code no Sprite

Uma das opções:

- Conector **Claude** ou de chave da Anthropic no painel (Connectors), liberado
  para `zelador`. O `scripts/run.sh` acha o gateway sozinho e o Claude Code usa
  a API sem chave no Sprite.
- Ou entre no Sprite (`fly sprites console -s zelador`) e faça login no `claude`.

### 4. Código e serviço (dentro do Sprite)

```bash
fly sprites console -o SUA-ORG -s zelador
# já dentro do Sprite:
git clone https://github.com/LofiJon/Zelador-flyio ~/zelador
~/zelador/scripts/setup-sprite.sh
```

O script cria `~/.zelador.env` com um segredo novo, registra o serviço HTTP na
porta 8080 e imprime o segredo do webhook.

### 5. URL pública (no seu computador)

```bash
fly sprites config update -o SUA-ORG zelador --url-auth public
fly sprites info -o SUA-ORG zelador     # mostra a URL
```

### 6. Webhook no repositório

No repositório vigiado: Settings → Webhooks → Add webhook.

- Payload URL: `https://SUA-URL-DO-SPRITE/webhook`
- Content type: `application/json`
- Secret: o que o `setup-sprite.sh` imprimiu
- Events: só **Workflow runs**

Ou, de dentro do Sprite, com o escopo `admin:repo_hook` no conector:

```bash
cd ~/zelador && set -a && . ~/.zelador.env && set +a
python3 -m zelador hook LofiJon/Zelador-flyio https://SUA-URL-DO-SPRITE
```

O GitHub manda um `ping` na hora; em Recent Deliveries ele deve aparecer com 200.

### 7. Ligar de verdade

Teste primeiro com `ZELADOR_DRY_RUN=1` e veja o relatório. Depois troque para
`ZELADOR_DRY_RUN=0` em `~/.zelador.env` e reinicie o serviço.

## Comandos

```bash
python3 -m zelador serve                 # receptor de webhooks
python3 -m zelador check                 # gateway, conta do conector, Claude Code
python3 -m zelador status                # últimas runs tratadas
python3 -m zelador run OWNER/REPO RUN_ID # analisa uma run na mão
python3 -m zelador hook OWNER/REPO URL   # cadastra o webhook
```

## Configuração (`~/.zelador.env`)

| Variável | Padrão | Para quê |
|---|---|---|
| `ZELADOR_WEBHOOK_SECRET` | (obrigatória) | segredo do webhook |
| `ZELADOR_DRY_RUN` | `1` | `0` para abrir PRs e issues de verdade |
| `ZELADOR_REPOS` | todos | lista `owner/repo` vigiados |
| `ZELADOR_MIN_CONFIDENCE` | `0.7` | confiança mínima para abrir PR |
| `ZELADOR_MAX_CHANGED_FILES` | `8` | acima disso vira issue |
| `ZELADOR_CLAUDE_MODEL` | `sonnet` | modelo do Claude Code |
| `ZELADOR_CLAUDE_EFFORT` | `medium` | esforço do modelo (low, medium, high) |
| `ZELADOR_CLAUDE_BUDGET_USD` | `1.50` | teto de gasto por análise |
| `ZELADOR_NOTIFY_URL` | vazio | tópico ntfy para o aviso no celular |
| `ZELADOR_GITHUB_BASE` | descoberto | URL do gateway (só para depurar) |

## Testes

```bash
python3 -m unittest discover -s tests -t . -v
```

Os testes sobem um GitHub falso e um Claude Code falso, sem rede.

## Demo

A pasta `demo/` tem uma calculadora com testes e o workflow "Demo calculadora".
Numa branch, troque `a + b` por `a - b` em `demo/calc.py` e faça push: o
workflow falha e o Zelador abre o draft PR com o conserto. Passo a passo em
`demo/README.md`.
