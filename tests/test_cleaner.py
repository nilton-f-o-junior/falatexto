"""Testes do sanitizador estrutural e da remoção final de símbolos."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.cleaner import (
    limpar,
    limpar_markdown,
    limpar_simbolos,
    remover_simbolos,
    sanitizar,
)
from app.erros import ErroEntrada

DIRETORIO_CONFIG = Path(__file__).resolve().parents[1] / "config"


def test_remove_front_matter_yaml() -> None:
    texto = "---\ntitle: Teste\nautor: Ana\n---\n# Olá\nMundo."

    assert limpar_markdown(texto) == "Olá.\nMundo."


def test_remove_front_matter_vazio() -> None:
    assert limpar_markdown("---\n---\nTexto.") == "Texto."


def test_remove_front_matter_toml() -> None:
    texto = "+++\ntitle = 'Teste'\n+++\nTexto."

    assert limpar_markdown(texto) == "Texto."


def test_front_matter_no_meio_nao_e_removido() -> None:
    texto = "Antes.\n---\na: b\n---\nDepois."

    resultado = limpar_markdown(texto)
    assert "Antes." in resultado
    assert "a: b" in resultado
    assert "Depois." in resultado


def test_remove_bloco_de_codigo_com_linguagem() -> None:
    texto = "Antes.\n\n```python\nprint('oi')\n```\n\nDepois."

    assert limpar_markdown(texto) == "Antes.\n\nDepois."


def test_remove_bloco_de_codigo_com_til() -> None:
    texto = "Antes.\n~~~css\nbody { color: red; }\n~~~\nDepois."

    assert limpar_markdown(texto) == "Antes.\nDepois."


def test_remove_bloco_de_codigo_nao_fechado() -> None:
    texto = "Antes.\n```\nconteúdo\nque não fecha"

    assert limpar_markdown(texto) == "Antes."


def test_preserva_codigo_inline_sem_crases() -> None:
    texto = "Use `nome_da_variavel` e `**literal**` no exemplo."

    assert limpar_markdown(texto) == "Use nome_da_variavel e **literal** no exemplo."


def test_codigo_inline_com_multiplas_crases() -> None:
    texto = "O comando é ``echo `teste` `` agora."

    assert limpar_markdown(texto) == "O comando é echo `teste` agora."


def test_codigo_inline_nao_vira_titulo_nem_enfase() -> None:
    texto = "# fora\n`# dentro` e `_literal_`"

    assert limpar_markdown(texto) == "fora.\n# dentro e _literal_"


def test_codigo_inline_preserva_simbolos_para_a_etapa_final() -> None:
    texto = "`R$ 10` e `50%`"

    assert limpar_markdown(texto) == "R$ 10 e 50%"


def test_remove_comentario_html_multilinha() -> None:
    texto = "Antes.\n<!-- comentário\ncom várias linhas -->\nDepois."

    assert limpar_markdown(texto) == "Antes.\nDepois."


def test_remove_script_e_estilo() -> None:
    texto = (
        "Antes.\n"
        "<script>alert('x')</script>\n"
        "<style>body { color: red; }</style>\n"
        "Depois."
    )

    assert limpar_markdown(texto) == "Antes.\nDepois."


def test_remove_tags_html_e_preserva_texto() -> None:
    texto = "<p>Olá <strong>mundo</strong>.</p><p>Fim</p>"

    assert limpar_markdown(texto) == "Olá mundo.\nFim"


def test_tag_br_vira_quebra_de_linha() -> None:
    texto = "Linha um<br>Linha dois<br/>Linha três"

    assert limpar_markdown(texto) == "Linha um\nLinha dois\nLinha três"


def test_tag_br_com_quebra_de_linha_no_html() -> None:
    texto = "Linha um<br>\nLinha dois"

    assert limpar_markdown(texto) == "Linha um\nLinha dois"


def test_decodifica_entidades_html() -> None:
    texto = "A&amp;B &lt; C&nbsp;D"

    assert limpar_markdown(texto) == "A&B < C D"


def test_remove_imagens() -> None:
    texto = "Antes ![descrição](imagem.png) depois."

    assert limpar_markdown(texto) == "Antes depois."


def test_remove_imagem_de_referencia() -> None:
    texto = "Antes ![descrição][img] depois."

    assert limpar_markdown(texto) == "Antes depois."


def test_links_inline_viram_texto() -> None:
    texto = "Veja [a documentação](https://exemplo.com) agora."

    assert limpar_markdown(texto) == "Veja a documentação agora."


def test_link_inline_com_parenteses_na_url() -> None:
    texto = "Veja [Wiki](https://en.wikipedia.org/wiki/Foo_(bar))."

    assert limpar_markdown(texto) == "Veja Wiki."


def test_imagem_inline_com_parenteses_na_url() -> None:
    texto = "Antes ![foto](https://exemplo.com/foto_(1).png) depois."

    assert limpar_markdown(texto) == "Antes depois."


def test_urls_soltas_sao_removidas() -> None:
    texto = "Acesse https://exemplo.com/path?q=1 e www.exemplo.com agora."

    assert limpar_markdown(texto) == "Acesse e agora."


def test_url_entre_parenteses_e_removida() -> None:
    assert limpar_markdown("Site (https://exemplo.com).") == "Site."


def test_url_dentro_de_codigo_inline_e_preservada() -> None:
    assert limpar_markdown("`https://exemplo.com`") == "https://exemplo.com"


def test_remove_emojis_por_faixas_unicode() -> None:
    texto = "Olá 🦄 mundo 👨‍👩‍👧‍👦 e ❤️ fim."

    assert limpar_markdown(texto) == "Olá mundo e fim."


def test_remove_emoji_com_seletor_e_zwj_fora_da_lista() -> None:
    texto = "Teste 🫠, 🧑‍💻 e 1️⃣ agora."

    assert limpar_markdown(texto) == "Teste, e agora."


def test_preserva_acentos_ñ_e_pontuacao_ao_remover_emojis() -> None:
    texto = "Ação, ñ, ¿Qué?, ¡Hola!; fim. 🦄"

    assert limpar_markdown(texto) == "Ação, ñ, ¿Qué?, ¡Hola!; fim."


def test_remover_simbolos_tambem_remove_emojis_fora_da_lista() -> None:
    assert remover_simbolos("A 🦄 B 🧑‍💻 C", ()) == "A B C"


def test_links_de_referencia_viram_texto() -> None:
    texto = "Veja [a documentação][doc] agora.\n[doc]: https://exemplo.com"

    assert limpar_markdown(texto) == "Veja a documentação agora."


def test_definicoes_de_link_sao_removidas() -> None:
    texto = "Texto.\n[doc]: https://exemplo.com \"Título\"\nFim."

    assert limpar_markdown(texto) == "Texto.\nFim."


def test_referencias_de_nota_sao_removidas() -> None:
    texto = "Texto[^1].\n\n[^1]: Conteúdo da nota."

    assert limpar_markdown(texto) == "Texto.\n\nConteúdo da nota."


def test_autolink_html_e_removido() -> None:
    texto = "Acesse <https://exemplo.com> agora."

    assert limpar_markdown(texto) == "Acesse agora."


def test_titulo_atx_recebe_ponto() -> None:
    assert limpar_markdown("# Título") == "Título."


def test_titulo_atx_com_pontuacao_nao_duplica() -> None:
    assert limpar_markdown("## Já tem ponto.") == "Já tem ponto."
    assert limpar_markdown("### Pergunta?") == "Pergunta?"
    assert limpar_markdown("#### Exclamação!") == "Exclamação!"


def test_titulo_atx_com_cerquilhas_finais() -> None:
    assert limpar_markdown("### Título ###") == "Título."


def test_titulo_setext() -> None:
    texto = "Título principal\n=================\n\nSubtítulo\n---------"

    assert limpar_markdown(texto) == "Título principal.\n\nSubtítulo."


def test_citacao_remove_marcadores() -> None:
    texto = "> Primeira linha\n> > Segunda linha"

    assert limpar_markdown(texto) == "Primeira linha\nSegunda linha"


def test_linha_horizontal_e_removida() -> None:
    texto = "Antes.\n\n---\n\n***\n\n___\n\nDepois."

    assert limpar_markdown(texto) == "Antes.\n\nDepois."


def test_listas_nao_ordenadas() -> None:
    texto = "- Um\n* Dois\n+ Três"

    assert limpar_markdown(texto) == "Um\nDois\nTrês"


def test_listas_ordenadas() -> None:
    texto = "1. Um\n2) Dois"

    assert limpar_markdown(texto) == "Um\nDois"


def test_lista_de_tarefas() -> None:
    texto = "- [x] Feito\n- [ ] Pendente"

    assert limpar_markdown(texto) == "Feito\nPendente"


def test_tabela_e_removida_por_completo() -> None:
    texto = (
        "Antes.\n\n"
        "| Nome | Idade |\n"
        "| --- | ---: |\n"
        "| Ana | 30 |\n\n"
        "Depois."
    )

    assert limpar_markdown(texto) == "Antes.\n\nDepois."


def test_tabela_sem_bordas_externas_e_removida() -> None:
    texto = (
        "Antes.\n\n"
        "Nome | Idade\n"
        "--- | ---\n"
        "Ana | 30\n\n"
        "Depois."
    )

    assert limpar_markdown(texto) == "Antes.\n\nDepois."


def test_texto_com_barra_vertical_sem_tabela_e_preservado() -> None:
    texto = "Use a | b como operador lógico."

    assert limpar_markdown(texto) == texto


def test_enfase_e_tachado() -> None:
    texto = (
        "**negrito** *itálico* __forte__ _ênfase_ "
        "~~riscado~~ ***ambos***"
    )

    assert limpar_markdown(texto) == (
        "negrito itálico forte ênfase riscado ambos"
    )


def test_underscore_interno_e_preservado() -> None:
    texto = "nome_da_variavel e _privado e foo_bar_baz"

    assert limpar_markdown(texto) == "nome_da_variavel e _privado e foo_bar_baz"


def test_asteriscos_de_multiplicacao_sao_preservados() -> None:
    texto = "Calcule 2 * 3 * 4 e também 2*3*4."

    assert limpar_markdown(texto) == "Calcule 2 * 3 * 4 e também 2*3*4."


def test_escapes_de_markdown_sao_preservados_como_texto() -> None:
    texto = r"Literal \*não é itálico\* e \_não é ênfase\_."

    assert limpar_markdown(texto) == "Literal *não é itálico* e _não é ênfase_."


def test_normaliza_espacos_e_linhas() -> None:
    texto = "  Muito   espaço.\n\n\n\nOutra\tlinha.  "

    assert limpar_markdown(texto) == "Muito espaço.\n\nOutra linha."


def test_normaliza_espacos_unicode() -> None:
    texto = "Muito\u2003espaço\u202festreito."

    assert limpar_markdown(texto) == "Muito espaço estreito."


def test_texto_vazio() -> None:
    assert limpar_markdown("") == ""
    assert limpar_markdown("  \n\t\n") == ""


def test_somente_estrutura_fica_vazio() -> None:
    texto = "# Título\n\n---\n\n- item\n\n```\ncódigo\n```"

    assert limpar_markdown(texto) == "Título.\n\nitem"


def test_limpar_markdown_nao_remove_simbolos_da_etapa_final() -> None:
    texto = (
        "Custa R$ 10,00 (50%) no dia 1º; faixa 22–31; "
        "nome_da_variavel e d'água."
    )

    resultado = limpar_markdown(texto)
    assert "R$" in resultado
    assert "%" in resultado
    assert "º" in resultado
    assert "–" in resultado
    assert "nome_da_variavel" in resultado
    assert "d'água" in resultado


def test_remover_simbolos_com_lista_explicita() -> None:
    assert remover_simbolos("Olá → mundo 😀", ("→", "😀")) == "Olá mundo"


def test_remover_simbolos_prioriza_maior_sequencia() -> None:
    assert remover_simbolos("A&nbsp;B", ("&", "&nbsp;")) == "A B"


def test_remover_simbolos_preserva_palavras_e_pontuacao() -> None:
    texto = "nome_da_variavel, d'água, 22-31 e 50%."

    assert remover_simbolos(texto, ("→", "😀", "#")) == texto


def test_remover_simbolos_trata_hifen_com_contexto() -> None:
    texto = "palavra - palavra; a -- b; 22-31 e guarda-chuva."

    assert (
        remover_simbolos(texto, ())
        == "palavra palavra; a b; 22-31 e guarda-chuva."
    )


def test_remover_simbolos_trata_sublinhado_com_contexto() -> None:
    texto = "nome_da_variavel; _nome_; a__b; _ e __ soltos."

    assert (
        remover_simbolos(texto, ())
        == "nome_da_variavel; nome; a b; e soltos."
    )


def test_remover_simbolos_trata_apostrofo_com_contexto() -> None:
    texto = "d'água, d’água, aspas 'soltas' e 'palavra'."

    assert (
        remover_simbolos(texto, ())
        == "d'água, d’água, aspas soltas e palavra."
    )


def test_remover_simbolos_preserva_pontuacao_e_acentos() -> None:
    texto = "Ação, ñ, ¿Qué?, ¡Hola!; fim."

    assert remover_simbolos(texto, ()) == texto


@pytest.mark.parametrize("travessao", ["—", "–"])
def test_travessao_isolado_entre_palavras_e_pausa_de_fala(
    travessao: str,
) -> None:
    texto = f"palavra {travessao} palavra"

    assert limpar_markdown(texto) == texto
    assert remover_simbolos(texto, ()) == texto
    assert limpar_simbolos(texto, diretorio_config=DIRETORIO_CONFIG) == texto


def test_remover_simbolos_com_gerador() -> None:
    simbolos = (simbolo for simbolo in ("→", "😀"))

    assert remover_simbolos("A → B 😀 C", simbolos) == "A B C"


def test_remover_simbolos_lista_vazia_apenas_normaliza() -> None:
    assert remover_simbolos("  A   B  ", ()) == "A B"


def test_remover_simbolos_rejeita_string_como_lista() -> None:
    with pytest.raises(ErroEntrada):
        remover_simbolos("A → B", "→")  # type: ignore[arg-type]


def test_limpar_simbolos_com_configuracao_real() -> None:
    texto = "Olá → mundo 😀 R$ 10 # fim"

    assert limpar_simbolos(texto, diretorio_config=DIRETORIO_CONFIG) == "Olá mundo 10 fim"


def test_limpar_simbolos_preserva_simbolos_semanticos_ja_normalizados() -> None:
    texto = "Cem por cento, nome_da_variavel, d'água e 22-31."

    resultado = limpar_simbolos(texto, diretorio_config=DIRETORIO_CONFIG)
    assert "nome_da_variavel" in resultado
    assert "d'água" in resultado
    assert "22-31" in resultado


def test_limpar_simbolos_com_lista_fornecida() -> None:
    assert limpar_simbolos("A → B", ("→",)) == "A B"


def test_aliases_do_sanitizador() -> None:
    assert limpar("# Título") == limpar_markdown("# Título")
    assert sanitizar("# Título") == limpar_markdown("# Título")


def test_limpar_markdown_exige_string() -> None:
    with pytest.raises(ErroEntrada):
        limpar_markdown(None)  # type: ignore[arg-type]


def test_remover_simbolos_exige_string() -> None:
    with pytest.raises(ErroEntrada):
        remover_simbolos(None, ())  # type: ignore[arg-type]


def test_limpar_simbolos_texto_invalido() -> None:
    with pytest.raises(ErroEntrada):
        limpar_simbolos(None)  # type: ignore[arg-type]


def test_documento_completo() -> None:
    texto = """---
title: Exemplo
---

# Introdução

Este é um **texto** com [link](https://exemplo.com), `código_inline` e uma
imagem ![alt](foto.png).

> Uma citação.

- Primeiro item
- Segundo item

| Nome | Valor |
| --- | ---: |
| Ana | 10 |

```python
print("ignorado")
```

Fim.
"""

    esperado = (
        "Introdução.\n\n"
        "Este é um texto com link, código_inline e uma\n"
        "imagem.\n\n"
        "Uma citação.\n\n"
        "Primeiro item\n"
        "Segundo item\n\n"
        "Fim."
    )

    assert limpar_markdown(texto) == esperado
