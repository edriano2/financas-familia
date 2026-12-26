"""Uma prévia para cada importação; CSV diário e PDF final usam o mesmo histórico."""
import hashlib
from pathlib import Path
import pandas as pd
import streamlit as st
from conciliacao import (ler_fatura_itau, padronizar_importacao, planejar_importacao,
                         aplicar_plano, FATURA_COLUNAS, conflitos_de_vinculo, ErroVinculoDuplicado, vincular_pagamentos_ofx)
from financeiro import agrupar_cartoes, resolver_cartao, hoje_local, mudar_mes
from datetime import date
from ptbr import data_br, mes_br, moeda_br, tabela_br
from parsers import parse_csv_extrato, parse_ofx, aplicar_regras_classificacao
from pluggy_ui import secao_pluggy


def assinatura(df):
    return hashlib.sha256(df.fillna("").astype(str).to_csv(index=False).encode()).hexdigest()


def preparar_arquivo(conteudo, nome, existentes, cartoes, regras, conta="Conta Itaú", cartao="", faturas=None):
    ext = Path(nome).suffix.lower()
    fatura = None
    if ext == ".csv":
        dados = parse_csv_extrato(conteudo, conta, nome, hoje_local().year)
    elif ext == ".ofx":
        dados = parse_ofx(conteudo, conta, nome)
    elif ext == ".pdf":
        if not cartao:
            raise ValueError("Cadastre e selecione o cartão da fatura.")
        resultado = ler_fatura_itau(conteudo, cartao, nome)
        dados = pd.concat([resultado["atuais"], resultado["futuros"]], ignore_index=True)
        fatura = resultado["fatura"]
    else:
        raise ValueError("Selecione CSV Multibanco, OFX ou PDF de fatura Itaú.")
    dados = padronizar_importacao(dados, cartoes, cartao)
    dados = aplicar_regras_classificacao(dados, regras)
    dados = vincular_pagamentos_ofx(dados, existentes, cartoes, faturas)
    nao_cadastrados = [c for c in dados.get("conta", []) if "master" in str(c).lower() and not resolver_cartao(c, cartoes)]
    if nao_cadastrados:
        raise ValueError("Selecione o cartão Itaú que receberá as compras Mastercard do CSV.")
    if dados.empty:
        raise ValueError("Nenhum lançamento foi identificado. Confira o formato do arquivo.")
    return dict(plano=planejar_importacao(existentes, dados, cartoes), fatura=fatura,
                assinatura=assinatura(existentes), assinatura_cartoes=assinatura(cartoes),
                conteudo=conteudo, nome=nome, conta=conta, cartao=cartao)


def conferir_fatura(df, cartoes, fatura):
    from financeiro import itens_faturas
    dados = itens_faturas(df, cartoes)
    if "status_conciliacao" not in dados:
        dados["status_conciliacao"] = ""
    alvo = dados[dados["_cartao"].eq(fatura["cartao"]) & dados["_mes_fatura"].eq(fatura["mes_fatura"]) & ~dados["_pagamento"]]
    confirmados = alvo[alvo["status_conciliacao"].eq("Conciliado")]
    soma = round(-confirmados["_sinal"].sum(), 2)
    pendentes = len(alvo[~alvo["status_conciliacao"].eq("Conciliado")])
    return soma, pendentes


def tela_importacao(existentes, cartoes, regras, ocultar=False, eh_admin=False):
    from sqlite_services import (reescrever_lancamentos, salvar_fatura, carregar_dados,
                                 carregar_faturas, arquivar_arquivo_local)
    st.subheader("Importar e conciliar")
    st.caption("Durante o mês: envie o CSV Multibanco completo quantas vezes precisar. Depois: envie o PDF da fatura Itaú para conferir as compras e parcelas. Use OFX para complementar a conta corrente.")
    etapa_anterior = st.session_state.get("importacao_analisada") or {}
    conta = st.text_input("Nome da conta do OFX", value=etapa_anterior.get("conta", "Conta Itaú"), key="import_conta")
    configs = agrupar_cartoes(cartoes)
    opcoes = configs["cartao"].tolist() if not configs.empty else []
    selecao_cartao = {} if "import_cartao" in st.session_state else {"index": opcoes.index(etapa_anterior["cartao"]) if etapa_anterior.get("cartao") in opcoes else 0}
    cartao = st.selectbox("Cartão Itaú para o CSV e a fatura PDF", opcoes, key="import_cartao", **selecao_cartao) if opcoes else ""
    if not opcoes:
        st.info("Cadastre o cartão em Mais → Cartões para importar compras ou faturas. OFX de conta corrente pode ser importado normalmente.")
    arquivo = st.file_uploader("CSV Multibanco, OFX conta corrente ou PDF fatura Itaú", type=["csv", "ofx", "pdf"], key="import_arquivo")
    dados_pluggy = secao_pluggy(cartao, eh_admin=eh_admin, ocultar=ocultar)
    if dados_pluggy is not None and not dados_pluggy.empty:
        try:
            dados = padronizar_importacao(dados_pluggy, cartoes, cartao)
            dados = aplicar_regras_classificacao(dados, regras)
            dados = vincular_pagamentos_ofx(dados, existentes, cartoes, st.session_state.get("faturas_conciliadas"))
            st.session_state["importacao_analisada"] = dict(
                plano=planejar_importacao(existentes, dados, cartoes), fatura=None,
                assinatura=assinatura(existentes), assinatura_cartoes=assinatura(cartoes),
                conteudo=b"pluggy", nome="pluggy.json", conta=conta, cartao=cartao)
        except Exception as erro:
            st.error(f"Não foi possível preparar a importação do Pluggy: {erro}")
    if arquivo and st.button("Analisar arquivo", type="primary", key="analisar_importacao", width="stretch"):
        st.session_state.pop("importacao_analisada", None)
        prefixo = "revisar_" + hashlib.sha256(arquivo.getvalue()).hexdigest()[:12] + "_"
        for chave_antiga in list(st.session_state):
            if str(chave_antiga).startswith(prefixo):
                del st.session_state[chave_antiga]
        try:
            st.session_state["importacao_analisada"] = preparar_arquivo(arquivo.getvalue(), arquivo.name, existentes, cartoes, regras, conta, cartao, st.session_state.get("faturas_conciliadas"))
        except Exception as erro:
            st.error(f"Não foi possível preparar a importação: {erro}")
    analise = st.session_state.get("importacao_analisada")
    if not analise:
        return
    # Trocar o upload não permite gravar a prévia de um arquivo anterior.
    if arquivo and (arquivo.name != analise["nome"] or arquivo.getvalue() != analise["conteudo"]):
        st.info("O arquivo mudou. Clique em Analisar arquivo para atualizar a prévia.")
        return
    if analise["cartao"] != cartao or analise["conta"] != conta:
        st.info("A conta ou o cartão selecionado mudou. Analise o arquivo novamente.")
        return
    plano = analise["plano"]
    resumo_atual = st.empty()
    aviso_pagamentos = st.empty()
    fatura = analise["fatura"]
    if fatura:
        from telas_financeiras import brl
        from telas_financeiras import selecionar_mes
        st.markdown("**Competência dos gastos desta fatura**")
        padrao = fatura["mes_competencia"]
        salvas = st.session_state.get("faturas_conciliadas", pd.DataFrame())
        if not salvas.empty:
            anterior = salvas[salvas["cartao"].eq(fatura["cartao"]) & salvas["mes_fatura"].eq(fatura["mes_fatura"])]
            if not anterior.empty:
                padrao = anterior.iloc[-1].get("mes_competencia") or padrao
        competencia = selecionar_mes("competencia_pdf_" + fatura["hash_arquivo"][:12], padrao=padrao)
        fatura["mes_competencia"] = competencia
        vencimento = date.fromisoformat(fatura["mes_fatura"] + "-01")
        for item in plano:
            r = item["registro"]
            mes_item = date.fromisoformat(r["mes_fatura"] + "-01")
            delta = (mes_item.year-vencimento.year)*12 + mes_item.month-vencimento.month
            r["mes_ref"] = mudar_mes(date.fromisoformat(competencia + "-01"), delta).strftime("%Y-%m")
        st.success(f"Gastos de {mes_br(competencia)} · Fatura com vencimento em {data_br(fatura['vencimento'])} · Total {brl(fatura['total_fatura'], ocultar)}.")
        st.caption("O padrão é o mês anterior ao vencimento. Confira a competência acima: ela define a DRE e o mês dos gastos, sem alterar o vencimento nem a data original das compras. As parcelas futuras seguem os meses seguintes.")
        st.caption("O pagamento da fatura anterior mostrado no PDF não gera um novo débito. Vincule o pagamento real importado no CSV/OFX na tela de Cartões.")
    arquivo_id = hashlib.sha256(analise["conteudo"]).hexdigest()[:12]
    def chave_correspondencia(item):
        return f"revisar_{arquivo_id}_{item['numero']}"

    escolhas = dict(analise.get("escolhas", {}))
    # Migra as escolhas antigas uma única vez. Daqui em diante, somente o callback
    # atualiza a decisão: mudanças na lista de opções não restauram valores antigos.
    if not analise.get("selecao_exclusiva"):
        for item in plano:
            chave = chave_correspondencia(item)
            if chave in st.session_state and item["numero"] not in escolhas:
                valor = st.session_state[chave]
                escolhas[item["numero"]] = "" if valor == "NOVO" else valor
        analise["escolhas"] = dict(escolhas)
        analise["selecao_exclusiva"] = True

    def registrar_escolha(numero, chave):
        etapa = st.session_state.get("importacao_analisada")
        if etapa is None:
            return
        valor = st.session_state[chave]
        etapa.setdefault("escolhas", {})[numero] = "" if valor == "NOVO" else valor

    conflitos = conflitos_de_vinculo(plano, escolhas)
    itens_conflitantes = {i["numero"] for grupo in conflitos.values() for i in grupo}
    antigos = existentes.fillna("").set_index("id_transacao", drop=False)

    def renderizar_correspondencia(item, destacado=False):
        r = item["registro"]
        numero = item["numero"] + 1
        texto = f"Item {numero} · {data_br(r['data'])} · {r['descricao']}"
        if destacado:
            st.error(texto, icon=":material/link_off:")
        else:
            st.markdown(f"**{texto}**")
        st.caption(f"{r['conta']} · {moeda_br(r['valor'], ocultar)} · Fatura {mes_br(r.get('mes_fatura', ''))}")
        if not item["revisar"]:
            st.caption("Esta linha tinha um vínculo automático. Você pode corrigi-lo aqui.")
        atual = escolhas.get(item["numero"], item["destino"] or "PENDENTE")
        ocupados = {escolhas.get(i["numero"], i["destino"]) for i in plano if i["numero"] != item["numero"]}
        candidatos_livres = [d for d in dict.fromkeys([item["destino"], *item["candidatos"]]) if d and (d not in ocupados or d == atual)]
        opcoes_match = ["PENDENTE", *candidatos_livres, "NOVO", "IGNORAR"]
        def rotulo(valor):
            if valor == "PENDENTE":
                return "Escolha como tratar este item"
            if valor == "NOVO":
                return "É uma operação diferente: incluir nova"
            if valor == "IGNORAR":
                return "Ignorar este item do arquivo"
            a = antigos.loc[valor]
            return f"Vincular: {data_br(a['data'])} · {a['descricao']} · {moeda_br(a['valor'], ocultar)}"
        chave = chave_correspondencia(item)
        anterior = "NOVO" if atual == "" else atual
        if anterior not in opcoes_match:
            anterior = "PENDENTE"
            escolhas[item["numero"]] = "PENDENTE"
            analise.setdefault("escolhas", {})[item["numero"]] = "PENDENTE"
        if chave not in st.session_state or st.session_state[chave] != anterior:
            st.session_state[chave] = anterior
        st.selectbox(f"Correspondência do item {numero}", opcoes_match, format_func=rotulo, key=chave,
                     on_change=registrar_escolha, args=(item["numero"], chave))
        resolvido = atual not in ("PENDENTE", None) and (bool(atual) or item["numero"] in escolhas) and item["numero"] not in itens_conflitantes
        if resolvido:
            st.success("✓ Item resolvido. Esta decisão será usada na confirmação.")
        elif not candidatos_livres:
            st.caption("Todos os candidatos desta linha já foram usados. Confira se é outra operação ou se deve ignorar o item.")

    if conflitos:
        destino_texto = "lançamento do histórico" if len(conflitos) == 1 else "lançamentos do histórico"
        st.error(f"{len(itens_conflitantes)} itens têm vínculos duplicados em {len(conflitos)} {destino_texto}. Corrija os destaques abaixo para continuar.", icon=":material/error:")
        st.caption("Os números identificam os itens na lista importada e na prévia abaixo.")
        for destino, grupo in conflitos.items():
            with st.container(border=True, key=f"ff_conflito_vinculo_{hashlib.sha256(str(destino).encode()).hexdigest()[:12]}"):
                numeros = ", ".join(str(i["numero"] + 1) for i in grupo)
                st.markdown(f"### Vínculo duplicado · itens {numeros}")
                if destino in antigos.index:
                    alvo = antigos.loc[destino]
                    st.markdown("**Ambos apontam para este lançamento:**" if len(grupo) == 2 else "**Todos apontam para este lançamento:**")
                    st.write(f"{data_br(alvo['data'])} · {alvo['descricao']} · {moeda_br(alvo['valor'], ocultar)} · {alvo['conta']}")
                st.caption("Mantenha somente uma correspondência para esse lançamento. Nos outros itens, escolha outro lançamento, inclua como nova operação ou ignore a linha após conferir.")
                for item in grupo:
                    renderizar_correspondencia(item, destacado=True)
    for item in plano:
        if item["numero"] in itens_conflitantes:
            continue
        if not item["revisar"] and item["numero"] not in escolhas and chave_correspondencia(item) not in st.session_state:
            continue
        r = item["registro"]
        escolhido = escolhas.get(item["numero"], item["destino"] or "PENDENTE")
        ok = escolhido != "PENDENTE" and (bool(escolhido) or item["numero"] in escolhas)
        marca = "✓ " if ok else "○ "
        with st.expander(f"{marca}Item {item['numero'] + 1} · {data_br(r['data'])} · {r['descricao']}", expanded=not ok):
            renderizar_correspondencia(item)
    # A prévia é sempre derivada das escolhas atuais, nunca das sugestões originais.
    analise["escolhas"] = dict(escolhas)
    conflitos = conflitos_de_vinculo(plano, escolhas)
    itens_conflitantes = {i["numero"] for grupo in conflitos.values() for i in grupo}
    estados = {}
    for item in plano:
        n = item["numero"]
        destino = escolhas.get(n, item["destino"])
        if n in itens_conflitantes:
            situacao = "Vínculo duplicado"
        elif destino == "PENDENTE" or (item["revisar"] and n not in escolhas):
            situacao = "Aguardando escolha"
        elif destino == "IGNORAR":
            situacao = "Ignorado"
        elif destino:
            situacao = "Vinculado ao histórico"
        else:
            situacao = "Incluir como novo"
        estados[n] = (situacao, destino)
    pagamentos_pendentes = [i for i in plano if i["registro"].get("categoria") == "Pagamento de fatura" and not i["registro"].get("mes_fatura") and estados[i["numero"]][0] != "Ignorado"]
    if pagamentos_pendentes:
        numeros_pagamentos = ", ".join(str(i["numero"] + 1) for i in pagamentos_pendentes)
        aviso_pagamentos.warning(f"Pagamento de fatura reconhecido nos itens {numeros_pagamentos}. O mês pago não está confirmado. Após importar, confira o vínculo em Cartões → Vincular pagamento bancário já importado.")
    with resumo_atual.container():
        with st.container(horizontal=True):
            st.metric("Novos", sum(s[0] == "Incluir como novo" for s in estados.values()))
            st.metric("Correspondentes", sum(s[0] == "Vinculado ao histórico" for s in estados.values()))
            st.metric("Revisar", sum(s[0] in ("Vínculo duplicado", "Aguardando escolha") for s in estados.values()))
            st.metric("Ignorados", sum(s[0] == "Ignorado" for s in estados.values()))
        st.caption("Prévia atualizada a cada escolha. As decisões anteriores são mantidas até confirmar ou analisar novamente o arquivo.")
    with st.expander("Ver todas as linhas e correspondências"):
        tabela = pd.DataFrame([dict(Item=i["numero"] + 1, Data=i["registro"]["data"], Conta=i["registro"]["conta"],
            Descrição=i["registro"]["descricao"], Valor=i["registro"]["valor"], OK="✓" if estados[i["numero"]][0] in ("Vinculado ao histórico", "Incluir como novo", "Ignorado") else "○",
            Fatura=i["registro"].get("mes_fatura", ""), Competência=i["registro"].get("mes_ref", ""), Situação=estados[i["numero"]][0],
            Correspondência=(str(antigos.loc[estados[i["numero"]][1], "descricao"]) if estados[i["numero"]][1] in antigos.index else "—")) for i in plano])
        tabela = tabela_br(tabela, dinheiro=["Valor"], datas=["Data"], meses=["Fatura", "Competência"])
        if ocultar:
            tabela["Valor"] = "••••"
        destaque = tabela.style.apply(lambda r: ["background-color: #FDE8EA; color: #9B1C31; font-weight: 700" if r["Item"] - 1 in itens_conflitantes else "" for _ in r], axis=1)
        st.dataframe(destaque, hide_index=True, width="stretch")
    try:
        proposta, novos, vinculados = aplicar_plano(existentes, plano, escolhas)
        pronto = True
        if fatura:
            total_conferido, pendencias = conferir_fatura(proposta, cartoes, fatura)
            if abs(total_conferido - float(fatura["total_fatura"])) > .01:
                st.error(f"Associações conferidas, mas o total ainda difere do PDF: PDF {moeda_br(fatura['total_fatura'], ocultar)} · Conciliado {moeda_br(total_conferido, ocultar)} · Diferença {moeda_br(float(fatura['total_fatura'])-total_conferido, ocultar)}. Revise as operações antes de confirmar.")
                pronto = False
            elif pendencias:
                st.warning(f"Há {pendencias} compra(s) provisória(s) nesse mês que não constam no PDF. A fatura pode ser importada, mas a conclusão do mês exigirá revisar essas compras em Cartões.")
    except ValueError as erro:
        if not isinstance(erro, ErroVinculoDuplicado):
            st.info(str(erro))
        pronto = False
    if st.button("Confirmar importação e conciliação", key="confirmar_importacao", disabled=not pronto, type="primary", width="stretch"):
        try:
            st.cache_data.clear()
            pacote_atual = carregar_dados()
            atual = pacote_atual[0]
            if assinatura(atual) != analise["assinatura"]:
                st.error("O histórico foi atualizado depois da análise. Analise o arquivo novamente para preservar as alterações.")
                return
            if assinatura(pacote_atual[5]) != analise["assinatura_cartoes"]:
                st.error("O cadastro dos cartões mudou. Analise o arquivo novamente para usar os limites e ciclos atualizados.")
                return
            reescrever_lancamentos(proposta)
            if fatura:
                salvar_fatura({**fatura, "status": "Conferida"})
            else:
                # Uma compra nova pode reabrir um mês que já havia sido conciliado.
                faturas = carregar_faturas()
                for _, existente in faturas.iterrows():
                    _, pendentes = conferir_fatura(proposta, cartoes, existente)
                    if pendentes and existente["status"] == "Mês conciliado":
                        salvar_fatura({**existente.to_dict(), "status": "Revisar pendências"})
            mime = {".csv": "text/csv", ".pdf": "application/pdf", ".json": "application/json", ".ofx": "application/x-ofx"}[Path(analise["nome"]).suffix.lower()]
            try:
                _, aviso = arquivar_arquivo_local(analise["conteudo"], analise["nome"], mime,
                                                fatura["mes_fatura"] if fatura else hoje_local().strftime("%Y-%m"))
            except Exception:
                aviso = "Os dados foram gravados; o arquivo não pôde ser arquivado no Drive."
            st.session_state["feedback_operacao"] = f"Importação concluída: {novos} novos e {vinculados} vinculados. " + aviso
            st.session_state.pop("importacao_analisada", None)
            st.rerun()
        except Exception as erro:
            st.error(f"Não foi possível concluir todas as etapas: {erro}. Reanalise o arquivo; a conciliação preserva os identificadores já gravados.")
