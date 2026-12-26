import unittest
from datetime import datetime, date, timezone
from unittest.mock import patch
import pandas as pd
import test_interface
import test_conflitos_vinculo
from test_financeiro import lanc, cartoes
from financeiro import saudacao_local, grupo_conta, filtrar_conta, ultimos_gastos
from bancos import logo_banco


class PainelCartoes(unittest.TestCase):
    abrir = test_interface.Interface.abrir

    def test_ultimas_movimentacoes_so_contas_sem_logo_bb(self):
        logo_banco.cache_clear()
        self.addCleanup(logo_banco.cache_clear)
        with patch('test_interface.lanc', return_value=lanc(conta='BB CC 123')):
            with patch('bancos.Path.read_bytes', side_effect=FileNotFoundError()):
                app = self.abrir()
                app.segmented_control(key='home_origem_gastos').set_value('Só contas').run()
        self.assertFalse(app.exception, str(app.exception))
        texto = '\n'.join(m.value for m in app.markdown)
        self.assertIn('mb-tx-card', texto)
        self.assertIn('data:image/svg+xml;base64,', texto)

    def test_saudacao_converte_utc_para_sao_paulo(self):
        self.assertEqual(saudacao_local(datetime(2026, 11, 25, 14, tzinfo=timezone.utc)), 'Bom dia')
        self.assertEqual(saudacao_local(datetime(2026, 11, 25, 20, tzinfo=timezone.utc)), 'Boa tarde')
        self.assertEqual(saudacao_local(datetime(2026, 11, 26, 1, tzinfo=timezone.utc)), 'Boa noite')

    def test_grupos_sem_perder_registros(self):
        nomes = ['BB CC 123', 'Banco do Brasil 456', 'Itaú 123', 'Conta Itaú 456', 'Master Itáu final 1234', 'Itaú Mastercard 5678']
        dados = pd.DataFrame([lanc(conta=n) for n in nomes])
        self.assertEqual([grupo_conta(n, cartoes()) for n in nomes], ['Contas BB']*2 + ['Contas Itaú']*2 + ['Cartões Itaú']*2)
        self.assertEqual(len(filtrar_conta(dados, 'Cartões Itaú', cartoes())), 2)
        self.assertTrue(logo_banco('BB CC 123').startswith('data:image/png;base64,'))

    def test_ultimos_gastos_bancos_cartoes_sem_parcelas_futuras_ou_pagamentos(self):
        dados = pd.DataFrame([lanc('2026-11-23', 'Master Itaú'), lanc('2026-11-24', 'BB'),
                              lanc('2026-12-03', 'Master Itaú'), lanc('2026-11-25', 'Itaú', status_conciliacao='Previsto'),
                              lanc('2026-11-25', 'Conta Itaú')])
        dados.loc[4, 'categoria'] = 'Pagamento de fatura'
        vistos = ultimos_gastos(dados, cartoes(), '2026-11', hoje=date(2026,11,25))
        self.assertEqual(vistos['conta'].tolist(), ['BB', 'Master Itaú'])

    def test_home_ordem_e_logo_fatura(self):
        app = self.abrir()
        texto = '\n'.join(m.value for m in app.markdown)
        marcadores = ['Orçamento do mês', 'Onde você mais gastou', 'Últimas movimentações', 'Faturas do mês de vencimento']
        posicoes = [texto.index(m) for m in marcadores]
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertIn('ff-banco-titulo', texto)

    def test_analise_categoria_e_conta_abrem_detalhes(self):
        app = self.abrir('analises')
        selecao = next(s for s in app.selectbox if s.label == 'Ver lançamentos de')
        selecao.select('Alimentação').run()
        self.assertFalse(app.exception, str(app.exception))
        self.assertTrue(any('Descrição' in d.value.columns and 'Banco' in d.value.columns for d in app.dataframe))

    def test_planejamento_dre_e_caixa_com_detalhes(self):
        app = self.abrir('analises')
        self.assertTrue(any(s.label == 'Detalhar por' for s in app.selectbox))
        app.session_state['tela_ativa'] = 'relatorios'
        app.run()
        self.assertFalse(app.exception, str(app.exception))
        self.assertTrue(any('Cartões Itaú' in e.label for e in app.expander))
        app.segmented_control(key='tipo_relatorio').set_value('Fluxo de Caixa').run()
        next(s for s in app.selectbox if s.label == 'Período para detalhar').select(0).run()
        self.assertFalse(app.exception, str(app.exception))
        self.assertTrue(any(b.label == 'Ver lançamentos deste período' for b in app.button))

    def test_menu_usuarios_e_relatorios(self):
        app = self.abrir('mais')
        self.assertTrue(any(b.key == 'hub_btn_usuarios' for b in app.button))
        app.button(key='hub_fluxo_caixa').click().run()
        self.assertEqual(app.segmented_control(key='tipo_relatorio').value, 'Fluxo de Caixa')
        self.assertFalse(app.exception, str(app.exception))

    def test_cria_categoria_no_editor_e_seleciona(self):
        import sqlite_services as gs
        app = self.abrir('extrato')
        next(b for b in app.button if b.label == 'Editar').click().run()
        next(i for i in app.text_input if i.label == 'Nome da nova categoria').input('Pets')
        pacote = list(self.dados_mock.return_value)
        pacote[1] = pd.concat([pacote[1], pd.DataFrame([dict(categoria='Pets', subcategoria='Geral', tipo='Despesa')])], ignore_index=True)
        with patch.object(gs, 'adicionar_categoria_subcategoria') as criar:
            criar.side_effect = lambda *args: setattr(self.dados_mock, 'return_value', tuple(pacote))
            next(b for b in app.button if b.label == 'Cadastrar e selecionar').click().run()
            criar.assert_called_once_with('Pets', 'Geral', 'Despesa')
        self.assertFalse(app.exception, str(app.exception))
        self.assertEqual(next(s for s in app.selectbox if s.key and s.key.startswith('edit_categoria_')).value, 'Pets')


class CorrespondenciaExclusiva(unittest.TestCase):
    dados = test_conflitos_vinculo.ConflitosVinculo.dados
    abrir = test_conflitos_vinculo.ConflitosVinculo.abrir

    def test_escolhas_exclusivas_com_candidatos_iguais(self):
        app = self.abrir()
        base, plano = self.dados()
        outro = base.iloc[0].to_dict()
        outro.update(id_transacao='historico-2', descricao='Segunda compra no histórico')
        app.session_state['base_teste'] = pd.concat([base, pd.DataFrame([outro])], ignore_index=True)
        analise = app.session_state['importacao_analisada']
        for item in analise['plano']:
            item.update(destino='', revisar=True, candidatos=['historico-1', 'historico-2'])
        analise['escolhas'] = {0:'PENDENTE', 1:'PENDENTE'}
        app.run()
        app.selectbox(key=self.prefixo+'_0').select('historico-1').run()
        self.assertFalse(any('Compra no histórico' in o for o in app.selectbox(key=self.prefixo+'_1').options))
        self.assertTrue(app.button(key='confirmar_importacao').disabled)
        app.selectbox(key=self.prefixo+'_1').select('historico-2').run()
        self.assertFalse(app.exception, str(app.exception))
        self.assertFalse(app.button(key='confirmar_importacao').disabled)
        self.assertEqual(app.dataframe[0].value['OK'].tolist(), ['✓','✓'])
        self.assertEqual(app.selectbox(key=self.prefixo+'_0').value, 'historico-1')
