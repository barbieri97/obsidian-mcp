# Landing page do obsidian-mcp

Página estática em HTML, CSS e JavaScript, independente do servidor MCP. Não há etapa de build nem dependências para instalar.

## Rodar localmente

Os caminhos são absolutos (`/css/...`), então a pasta `site` precisa ser a raiz do servidor:

```sh
cd site
python -m http.server 8000
```

Abra <http://localhost:8000>. Abrir o `index.html` direto do disco não funciona.

## Publicar na Vercel

1. Em **Add New → Project**, importe o repositório.
2. Em **Root Directory**, escolha `site`.
3. Mantenha **Framework Preset** em *Other*. Os demais campos vêm do `vercel.json`.
4. Publique.

O `ignoreCommand` cancela a publicação quando nada mudou em `site/`. Ele roda dentro do Root Directory, por isso compara só esta pasta.

Depois de definir o domínio, troque no `index.html` o valor de `og:image` pela URL completa (`https://dominio/assets/og.png`) e acrescente `og:url` e `<link rel="canonical">`. Parte das redes sociais ignora imagens com caminho relativo.

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `index.html` | Todo o texto da página |
| `css/style.css` | Estilos |
| `js/main.js` | Botões de copiar, rolagem e carregamento do 3D |
| `js/scenes.js` | As duas cenas e a pose de cada passo |
| `js/box.js`, `js/paper.js` | Caixa em geometria e papéis em textura |
| `assets/` | Capturas, imagens estáticas e fontes |
| `vendor/` | Three.js |

## Como o 3D funciona

- O Three.js é baixado na primeira interação (rolagem, toque, ponteiro ou teclado).
- Cada `data-step` do HTML corresponde a uma pose em `js/scenes.js`, na mesma ordem. Ao incluir ou remover um passo, ajuste os dois.
- Um quadro só é desenhado quando algo muda, e nada é desenhado fora da tela.
- A página usa imagens estáticas quando não há JavaScript ou WebGL por hardware, com movimento reduzido, economia de dados ou em aparelhos com até 2 GB de memória ou 2 núcleos.

## Arquivos de terceiros

- **Three.js 0.188.0** (MIT): `vendor/three.min.js` contém só as classes usadas, sem outras alterações. Para incluir outra classe, acrescente-a a um arquivo `entrada.js` com a lista atual de exportações e gere de novo:

  ```sh
  npm i three@0.188.0 esbuild
  npx esbuild entrada.js --bundle --minify --format=esm --legal-comments=inline --outfile=three.min.js
  ```

- **Instrument Sans** e **JetBrains Mono** (OFL 1.1), em `assets/fonts/`.
- **Capturas**: feitas no Obsidian, em um vault de teste com dados fictícios. O desenho foi criado pelas ferramentas do próprio servidor.
