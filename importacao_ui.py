"""Uma prévia para cada importação; CSV diário e PDF final usam o mesmo histórico."""
import hashlib
from pathlib import Path
import pandas as pd
import streamlit as st
from conciliacao import (ler_fatura_itau, padronizar_importacao, planejar_importacao,
                         aplicar_plano, FATURA_COLUNAS)
from financeiro import agrupar_cartoes, resolver_cartao, hoje_local, mudar_mes
from datetime import date
from ptbr import data_br, mes_br, moeda_br, tabela_br
from parsers import parse_csv_extrato, parse_ofx, aplicar_regras_classificacao


def assinatura(df):
    return hashlib.sha256(df.fillna("").astype(str).to_csv(index=False).encode()).hexdigest()


def preparar_arquivo(conteudo, nome, existentes, cartoes, regras, conta="Conta Itaú", cartao=""):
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


def tela_importacao(existentes, cartoes, regras, ocultar=False):
    from google_services import (reescrever_lancamentos, salvar_fatura, carregar_dados,
                                 carregar_faturas, upload_arquivo_drive)
    st.subheader("Importar e conciliar")
    st.caption("Durante o mês: envie o CSV Multibanco completo quantas vezes precisar. Depois: envie o PDF da fatura Itaú para conferir as compras e parcelas. Use OFX para complementar a conta corrente.")
    conta = st.text_input("Nome da conta do OFX", value="Conta Itaú", key="import_conta")
    configs = agrupar_cartoes(cartoes)
    opcoes = configs["cartao"].tolist() if not configs.empty else []
    cartao = st.selectbox("Cartão Itaú para o CSV e a fatura PDF", opcoes, key="import_cartao") if opcoes else ""
    if not opcoes:
        st.info("Cadastre o cartão em Mais → Cartões para importar compras ou faturas. OFX de conta corrente pode ser importado normalmente.")
    arquivo = st.file_uploader("CSV Multibanco, OFX conta corrente ou PDF fatura Itaú", type=["csv", "ofx", "pdf"], key="import_arquivo")
    if arquivo and st.button("Analisar arquivo", type="primary", key="analisar_importacao", width="stretch"):
        st.session_state.pop("importacao_analisada", None)
        try:
            st.session_state["importacao_analisada"] = preparar_arquivo(arquivo.getvalue(), arquivo.name, existentes, cartoes, regras, conta, cartao)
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
    qtd_revisao = sum(i["revisar"] for i in plano)
    with st.container(horizontal=True):
        st.metric("Novos", sum(not i["destino"] and not i["revisar"] for i in plano))
        st.metric("Correspondentes", sum(bool(i["destino"]) for i in plano))
        st.metric("Revisar", qtd_revisao)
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
    escolhas = {}
    antigos = existentes.fillna("").set_index("id_transacao", drop=False)
    for item in plano:
        if not item["revisar"]:
            continue
        r = item["registro"]
        with st.expander(f"Revisar: {data_br(r['data'])} · {r['descricao']}", expanded=True):
            from telas_financeiras import brl
            st.write(f"{r['conta']} · {brl(r['valor'], ocultar)} · Fatura {mes_br(r.get('mes_fatura', ''))}")
            opcoes_match = ["PENDENTE", *item["candidatos"], "NOVO", "IGNORAR"]
            def rotulo(valor):
                if valor == "PENDENTE":
                    return "Escolha como tratar esta linha"
                if valor == "NOVO":
                    return "É uma operação diferente: incluir nova"
                if valor == "IGNORAR":
                    return "Ignorar esta linha do arquivo"
                a = antigos.loc[valor]
                return f"Vincular: {data_br(a['data'])} · {a['descricao']} · {brl(a['valor'], ocultar)}"
            escolha = st.selectbox("Correspondência", opcoes_match, format_func=rotulo,
                                    key=f"revisar_{hashlib.sha256(analise['conteudo']).hexdigest()[:12]}_{item['numero']}")
            if escolha != "PENDENTE":
                escolhas[item["numero"]] = "" if escolha == "NOVO" else escolha
    with st.expander("Ver todas as linhas e correspondências"):
        tabela = pd.DataFrame([dict(Data=i["registro"]["data"], Conta=i["registro"]["conta"],
            Descrição=i["registro"]["descricao"], Valor=i["registro"]["valor"],
            Fatura=i["registro"].get("mes_fatura", ""), Competência=i["registro"].get("mes_ref", ""), Situação=i["motivo"], Destino=i["destino"]) for i in plano])
        tabela = tabela_br(tabela, dinheiro=["Valor"], datas=["Data"], meses=["Fatura", "Competência"])
        if ocultar:
            tabela["Valor"] = "••••"
        st.dataframe(tabela, hide_index=True, width="stretch")
    try:
        proposta, novos, vinculados = aplicar_plano(existentes, plano, escolhas)
        pronto = True
        if fatura:
            total_conferido, pendencias = conferir_fatura(proposta, cartoes, fatura)
            if abs(total_conferido - float(fatura["total_fatura"])) > .01:
                st.error("A soma dos lançamentos conciliados não bate com o total da fatura. Revise as correspondências antes de gravar.")
                pronto = False
            elif pendencias:
                st.warning(f"Há {pendencias} compra(s) provisória(s) nesse mês que não constam no PDF. A fatura pode ser importada, mas a conclusão do mês exigirá revisar essas compras em Cartões.")
    except ValueError as erro:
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
            mime = {".csv": "text/csv", ".pdf": "application/pdf", ".ofx": "application/x-ofx"}[Path(analise["nome"]).suffix.lower()]
            try:
                _, aviso = upload_arquivo_drive(analise["conteudo"], analise["nome"], mime,
                                                fatura["mes_fatura"] if fatura else hoje_local().strftime("%Y-%m"))
            except Exception:
                aviso = "Os dados foram gravados; o arquivo não pôde ser arquivado no Drive."
            st.session_state["feedback_operacao"] = f"Importação concluída: {novos} novos e {vinculados} vinculados. " + aviso
            st.session_state.pop("importacao_analisada", None)
            st.rerun()
        except Exception as erro:
            st.error(f"Não foi possível concluir todas as etapas: {erro}. Reanalise o arquivo; a conciliação preserva os identificadores já gravados.")
