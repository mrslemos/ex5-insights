# Como saem as versões do EX5 Insights

*English summary at the end.*

Quem instala o EX5 Insights pela loja do Home Assistant (Marketplace, ou HACS até a 2026.10) recebe a **release mais
recente do GitHub**. Commits no `main` sem release não chegam a ninguém. Cada release nova aparece para todos como
atualização pendente em **Configurações**. Por isso as releases são poucas e cada uma diz claramente o que muda.

## Numeração

Versionamento semântico: `MAIOR.MENOR.CORREÇÃO` (ex.: `0.2.4`).

| Muda | Quando | Exemplo |
|---|---|---|
| CORREÇÃO | Conserta um defeito, sem novidade | `0.2.4` → `0.2.5` |
| MENOR | Função nova ou mudança de comportamento | `0.2.5` → `0.3.0` |
| MAIOR | Algo deixa de funcionar como antes para quem já usa (configurar de novo, entidade renomeada, painel novo obrigatório) | `0.x` → `1.0.0` |

Enquanto a versão começar com `0.`, o projeto ainda está amadurecendo. A `1.0.0` sai quando as etapas planejadas
estiverem prontas e estáveis.

## O que vira release

- **Defeito que grava dado errado** (custo, kWh, local, bateria, viagens): sai logo, como versão de correção, mesmo
  sozinho. Quem usa acumula dado errado a cada dia.
- **Outros defeitos e novidades:** acumulam no `main` e saem juntos numa versão menor.
- **Só documentação** (README, este arquivo, imagens do repositório): basta o commit, sem release. A loja mostra o
  README direto do repositório.
- **No máximo uma publicação por dia** (push + release). O resto espera no computador até o dia seguinte.

## Versão de teste (beta)

Antes de uma versão menor ou maior, sai uma **pre-release** (ex.: `0.3.0-beta.1`). Só a recebe quem ligou, na loja, a
opção de versões beta do EX5 Insights. Depois de alguns dias sem problema com quem testou, sai a versão final
(`0.3.0`) para todos. Versões de correção urgentes não precisam de beta.

## Passo a passo

1. Conferir que nada pessoal vai junto (coordenadas, VIN, nomes de lugares, CSVs). O repositório é público.
2. Subir a versão em `custom_components/ex5_insights/const.py` (`VERSION`) e em `manifest.json` (`version`), iguais.
3. `python3 -m unittest discover tests`.
4. Commit e `git push`. Esperar o CI (tests, hassfest e hacs) passar.
5. Criar a release com tag `v<versão>` (ex.: `v0.2.5`, `v0.3.0-beta.1`) e notas em **português e inglês**, dizendo o
   que muda para quem usa. Beta: marcar como pre-release (`gh release create … --prerelease`).
6. Nunca apagar nem trocar uma release já publicada. Se der problema, sai outra versão de correção.

---

## English summary

Users installing from the Home Assistant store get the **latest GitHub release**; commits on `main` without a release
reach nobody, and every release shows up for everyone as a pending update.

- **Semantic versioning:** PATCH fixes a bug, MINOR adds features or changes behavior, MAJOR breaks something for
  existing users. `0.x` means the project is still maturing.
- **Bugs that record wrong data** (cost, kWh, place, battery, trips) ship right away as a patch release. Other fixes and
  features are batched into a minor release. Documentation-only changes need no release.
- **At most one publication (push + release) per day.**
- **Betas:** minor and major versions go out first as a pre-release (`0.3.0-beta.1`), for users who opted into beta
  versions, then as the final version a few days later.
- **Steps:** check for personal data, bump `VERSION` in `const.py` and `version` in `manifest.json`, run the tests,
  push, wait for CI, create the `v<version>` release with notes in Portuguese and English. Published releases are never
  deleted or replaced.
