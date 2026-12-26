# obsidian-mcp

[English](README.en.md)

Servidor MCP local que dá a um assistente acesso a **um** vault do Obsidian, usando a [CLI oficial do Obsidian](https://obsidian.md/help/cli) e a CLI nativa do plugin [Excalidraw](https://github.com/zsviczian/obsidian-excalidraw-plugin). Projeto independente, sem vínculo com o Obsidian ou o Excalidraw.

## Requisitos

- Obsidian 1.12.7 ou mais recente, aberto, com a CLI ativada em **Configurações → Geral → Interface de linha de comando**. Para gravar textos com `\` (LaTeX, código), a CLI precisa ter a opção `raw`; ela foi verificada no Obsidian 1.16.2.
- [uv](https://docs.astral.sh/uv/). Ele instala o Python 3.11+ se for preciso.
- Opcional: plugin Excalidraw 2.29.1 ou mais recente. Sem ele, as demais ferramentas funcionam normalmente.

## Instalação

Não há o que instalar à parte: o `uvx` baixa e executa o servidor.

### Claude Desktop

Em **Configurações → Desenvolvedor → Editar configuração**, adicione ao `claude_desktop_config.json` e reinicie o aplicativo:

```json
{
  "mcpServers": {
    "obsidian": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/barbieri97/obsidian-mcp", "obsidian-mcp"],
      "env": {
        "OBSIDIAN_VAULT": "Meu Vault",
        "OBSIDIAN_READ_ONLY": "true"
      }
    }
  }
}
```

Se o `uvx` não for encontrado, use o caminho completo dele (`which uvx` ou `where uvx`).

### Claude Code

```sh
claude mcp add obsidian -e OBSIDIAN_VAULT="Meu Vault" -e OBSIDIAN_READ_ONLY=true -- uvx --from git+https://github.com/barbieri97/obsidian-mcp obsidian-mcp
```

Os exemplos começam em somente leitura. Remova `OBSIDIAN_READ_ONLY` quando quiser permitir escrita.

## Configuração

| Variável | Uso |
|---|---|
| `OBSIDIAN_VAULT` | **Obrigatória.** Nome exato ou ID do vault. |
| `OBSIDIAN_CLI` | Caminho da CLI, se não for encontrada. No Windows, deve ser o `Obsidian.com`, não o `Obsidian.exe`. |
| `OBSIDIAN_READ_ONLY` | `true` remove todas as ferramentas que alteram algo. Padrão: `false`. |
| `OBSIDIAN_TIMEOUT` | Segundos por chamada, de 1 a 600. Padrão: `30`. |

## Ferramentas

**Leitura:** `search_notes`, `search_notes_context`, `read_note`, `list_files`, `list_folders`, `get_outline`, `get_backlinks`, `get_links`, `list_unresolved_links`, `list_orphans`, `list_tags`, `get_properties`, `list_tasks`, `list_templates`, `read_daily_note`.

**Escrita:** `create_note`, `append_to_note`, `prepend_to_note`, `set_property`, `remove_property`, `set_task_status`, `append_to_daily_note`, `move_note`, `rename_note`.

**Exclusão:** `trash_note`, somente para a lixeira.

**Excalidraw, leitura:** `excalidraw_info` (help, status e schema), `excalidraw_inspect`, `excalidraw_verify_save`.

**Excalidraw, escrita:** `excalidraw_create`, `excalidraw_open`, `excalidraw_edit`, `excalidraw_export` (SVG e PNG).

Não há comando genérico, `eval`, comandos de desenvolvedor, execução de scripts, nem gerenciamento de plugins ou temas.

## Riscos

- **O assistente lê e altera notas de verdade.** Tenha backup e teste primeiro em um vault separado.
- **O conteúdo lido vai para o modelo que você usa.** Não aponte o servidor para um vault com dados que não possam sair da sua máquina.
- **Injeção de instruções:** uma nota pode conter texto escrito para manipular o assistente. Revise as ações antes de aprovar e prefira o modo somente leitura para conteúdo de terceiros.
- **Abrir um desenho pode executar scripts** configurados nele. Por isso `excalidraw_open` não existe no modo somente leitura.
- Qualquer chamada pode abrir o Obsidian ou o vault, mesmo em somente leitura.

## Limitações

- A CLI aceita 4.095 bytes por argumento (medido no Windows e aplicado a todos os sistemas). Textos maiores são gravados em partes e relidos. A operação não é atômica: se falhar no meio, o erro informa o que ficou gravado. Com `heading`, o texto precisa caber em uma chamada. O máximo por chamada é 400.000 bytes.
- Substituir uma nota por um texto longo grava uma nota temporária, manda a original para a lixeira e renomeia a nova. A data de criação muda.
- Se a versão do Obsidian não tiver `raw`, textos com `\` são recusados em vez de corrompidos.
- A CLI só cria notas `.md` e não cria nem remove pastas isoladas. `move_note` exige que a pasta de destino exista.
- `trash_note` lê `.obsidian/app.json` e recusa se o vault estiver configurado para excluir permanentemente. Pastas de configuração com outro nome não são reconhecidas.
- `template` não pode ser combinado com `content`.
- Pedidos grandes ao Excalidraw passam por uma nota temporária `mcp-request-*.md`, que vai para a lixeira em seguida.
- A CLI do Excalidraw não aplica a pasta padrão de desenhos. O servidor a lê nas configurações do plugin e a informa ao assistente, que escolhe o caminho; você pode pedir outra pasta.
- Editar um desenho exige que ele esteja aberto. A edição é recusada se ele mudou desde a última leitura.
- A CLI real foi testada só no Windows. Em macOS e Linux, apenas com uma CLI simulada.

## Desenvolvimento

```sh
uv sync
uv run ruff check
uv run pytest -n auto
```

Os testes de integração **escrevem no vault indicado** e ficam desativados por padrão. Use um vault só para testes:

```sh
OBSIDIAN_MCP_INTEGRATION=1 OBSIDIAN_VAULT="vault-de-teste" uv run pytest tests/integration
```

## Créditos e licença

[MIT](LICENSE). O [obsidian-excalidraw-cli](https://github.com/zsviczian/obsidian-excalidraw-cli), de Zsolt Viczián (AGPL-3.0), foi consultado como documentação da CLI do Excalidraw. Nenhum código dele ou do plugin foi copiado.
