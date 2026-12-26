# Finanças da Família — conciliação, categorias e rateio

Aplicativo Streamlit com Google Sheets e Drive. Esta atualização foi validada com os padrões fornecidos: CSV Multibanco, OFX Itaú de conta corrente e PDF de fatura Itaú em duas colunas. Os arquivos particulares não acompanham o ZIP.

## Temas claro e escuro

O tema inicial é escuro em celulares (identificados pelo navegador) e claro no desktop. Em **Mais → Modo escuro**, é possível mudar a escolha; ela é mantida ao navegar e atualizar os componentes durante a sessão. Uma nova sessão usa novamente o padrão do dispositivo.

Textos e ícones acompanham a cor dos botões. Campos, listas de seleção, filtros, janelas de edição e estados de foco/desabilitado receberam ajustes de contraste. As cópias de CSS na raiz e em `assets` são equivalentes para as duas estruturas de publicação. Atualize `app.py`, ambos os arquivos CSS nos dois locais e `.streamlit/config.toml` juntos.

Validação desta revisão: 31 testes de inicialização/interface/cartões e navegador com desktop e celular emulados, nos dois temas. Os botões de menu, botões de salvar, seletores de modo e opções de seleção conferidos atingiram contraste mínimo de 4,5:1. Os testes usaram dados simulados, sem acesso à planilha real.

## Atualização de 25/11/2026: conciliação e acompanhamento do cartão

- As correspondências são exclusivas: um lançamento do histórico já associado deixa de aparecer nas outras escolhas. As decisões são preservadas ao atualizar a tela; itens resolvidos recebem ✓. O botão de confirmação depende também da conferência do total da fatura, com eventual diferença informada na tela.
- Início organizado em Orçamento do mês, Onde você mais gastou, Últimas movimentações e Faturas do mês de vencimento. Últimos gastos reúne contas e cartões, com filtro de origem; pagamentos de fatura e parcelas previstas ficam fora dessa lista.
- Faturas mostram a identidade do banco. O logo BB fornecido está em `assets/bb.png` e é usado também no extrato e nos detalhes dos relatórios.
- Filtros financeiros agrupam Contas BB, Contas Itaú e Cartões Itaú. O limite dos cartões adicionais não é somado em duplicidade.
- Em Análises, toque na barra de categoria ou conta, ou use o seletor, para consultar data, banco, descrição e valor. Selecione uma linha e use Editar lançamento selecionado para classificar ou dividir a compra original.
- Planejamento permite revisar os gastos do mês e editar lançamentos, com prioridade inicial para A Classificar. As metas continuam editáveis na mesma tela.
- Na janela do lançamento, expanda Cadastrar nova categoria ou subcategoria. Cadastrar e selecionar cria o cadastro e mantém o editor aberto; salve o lançamento para aplicar a escolha.
- DRE permite expandir grupo → categoria → conta → lançamentos no próprio relatório. Fluxo de Caixa permite tocar no ponto de saldo ou barra para abrir o resumo e usar Ver lançamentos deste período, inclusive no celular.
- Mais tem opções alinhadas à esquerda, ícones roxos e entradas separadas para DRE, Fluxo de Caixa e Usuários cadastrados e acessos. A gestão de usuários exige perfil Administrador. A saudação usa o fuso America/Sao_Paulo e os valores dos cards ficam à direita.

Validação: 86 testes automatizados; verificações adicionais de inicialização, relatórios e novos fluxos após os ajustes finais. Interface conferida em navegador com dados simulados, sem usar os Secrets ou alterar a planilha real.

## Interface, relatórios e padrão brasileiro

- **Editar no card:** não é preciso trocar de tela ou procurar o lançamento em outra lista. Categoria, subcategoria, divisão e exclusão ficam na janela da própria operação. Cancelar não grava alterações.
- **DRE:** cards no padrão roxo, distribuição da renda por Custos fixos, Gastos variáveis e Estilo de vida, mais a sobra ou a falta no mês. As barras representam a porcentagem da renda de fato registrada, sem percentuais inventados quando a renda é zero. Expanda cada grupo para ver suas categorias e use Organizar categorias nos grupos de gastos para personalizar.
- **Fluxo de Caixa:** cards de abertura, entradas, saídas e saldo final. O gráfico combina barras verdes/vermelhas e linha roxa de saldo, com visão semanal ou diária. Cada semana abrange sete dias a partir do dia 1; meses com 29 a 31 dias mostram uma quinta faixa.
- **PT-BR:** datas DD/MM/AAAA, meses MM/AAAA e moeda R$ 1.234,56. Campos de dinheiro e valores de rateio aceitam o padrão brasileiro; formatos ambíguos são sinalizados antes de gravar. Arquivos CSV exportados usam ponto e vírgula e vírgula decimal.

### Competência da fatura e data do pagamento

Exemplo: a fatura com vencimento em **11/2026** corresponde, por padrão, aos gastos de **10/2026**. As parcelas futuras seguem competências posteriores. O mês confirmado na importação é preservado na aba Faturas, na coluna mes_competencia. A data original da compra continua no histórico, mesmo para compras parceladas antigas.

A tela de Cartões consulta o **mês de vencimento** e identifica ao lado o **mês dos gastos**. Na DRE, selecione o mês dos gastos; no Fluxo de Caixa, a saída entra quando houver o pagamento efetivo. Fechar a conciliação não registra automaticamente um pagamento.

## Correspondências atualizadas e conflitos em destaque

A cada troca de correspondência, a prévia é recalculada: contadores de Novos, Correspondentes, Revisar e Ignorados, situação de cada item, destino escolhido e possibilidade de confirmar. As decisões já feitas são preservadas ao revisar outros itens ou sair e voltar à tela. A gravação no Google Sheets continua dependendo de Confirmar importação e conciliação.

Se dois ou mais itens apontarem ao mesmo lançamento, eles aparecem juntos em um bloco vermelho antes das demais revisões. O bloco mostra os números dos itens, suas descrições, datas e valores e o lançamento do histórico que está sendo repetido. Os mesmos itens ficam destacados na tabela completa. Os números são da lista importada, não das linhas físicas do PDF ou CSV.

O vínculo automático também pode ser corrigido no bloco de conflito. Quando a duplicidade é resolvida, os destaques e os contadores são atualizados. Analisar novamente o arquivo inicia uma nova revisão; apenas trocar uma correspondência não apaga as escolhas anteriores.

## Pagamentos da fatura Itaú no OFX

Débitos com os históricos **FATURA PAGA PERSONNALITE**, **FATURA PERSON MC BLACK** e **PERS BLACK 3619-7399** são reconhecidos como Pagamento de fatura. Variações de caixa, acentos e espaços são aceitas.

A saída fica no Fluxo de Caixa e não é repetida como uma despesa na DRE. Quando o Master Itaú estiver cadastrado, o pagamento recompõe seu limite. O mês pago é vinculado automaticamente quando houver uma fatura conhecida e uma correspondência clara; caso contrário, o app pede conferência do mês em Cartões → Vincular pagamento bancário já importado.

Se o OFX já tiver sido importado com outra categoria, reimporte o arquivo e confirme a conciliação. O registro existente é atualizado, sem gerar outra saída bancária nem um crédito artificial no cartão.

## Esqueci a senha

Nos Secrets, em `[app_config]`, defina `codigo_recuperacao = "um-codigo-longo"` (mínimo 8 caracteres). Na tela de login, toque em **Esqueci minha senha**. Deixe o usuário em branco para redefinir o administrador. São 5 tentativas, depois o bloqueio é de 15 minutos.

## Autorização pelo WhatsApp

Criar conta e trocar senha pela tela de login pedem um código enviado ao WhatsApp do administrador. Ative a apikey gratuita em https://www.callmebot.com/blog/free-api-whatsapp-messages e preencha `whatsapp_numero` e `whatsapp_apikey` em `[app_config]`. Sem isso, a criação de contas pela tela de login fica bloqueada. O CallMeBot é um serviço de terceiros, para uso pessoal, e o código passa pelos servidores dele.

## Instalação e atualização

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Mantenha o arquivo `.streamlit/secrets.toml` da instalação existente. Para uma instalação nova, copie `.streamlit/secrets.toml.example`, preencha os dados e compartilhe a planilha com a conta de serviço. Depois de instalar as dependências, também é possível executar `iniciar.bat`.

A atualização acrescenta as abas **Faturas**, **Rateios** e **Grupos_Gastos**, amplia **Regras_De_Para** e adiciona rastreabilidade à aba **Lancamentos**. A aba antiga Membros é preservada apenas por compatibilidade. Faça uma cópia da planilha antes da primeira execução da versão atualizada. A autenticação original foi mantida; altere a senha inicial em uma instalação nova.

Não houve acesso nem gravação na planilha real durante o desenvolvimento. As integrações de interface foram testadas com Google Sheets simulado.

## Fluxo recomendado: durante o mês e no fechamento

1. Cadastre o cartão e seus dias de fechamento/vencimento em **Mais → Cartões**.
2. Em **Lançar → Importar arquivo**, selecione o cartão Itaú que receberá os Mastercards do CSV. Envie o **CSV Multibanco completo** durante o mês, sempre que quiser atualizar os gastos.
3. Clique em **Analisar arquivo**. O app preserva cada origem do Multibanco: cartão, conta Itaú e outros bancos não se misturam. Parcelas futuras já presentes no CSV são distribuídas pelos meses de fatura correspondentes.
4. Confira as correspondências e resolva as linhas sinalizadas para revisão. Clique em **Confirmar importação e conciliação**. Reenviar o mesmo arquivo ou um extrato com período sobreposto mantém as operações já conhecidas.
5. Importe o **OFX** para complementar a conta corrente. O app preserva o FITID e a identificação de agência/conta. Se o CSV já trouxer uma operação com descrição diferente, a correspondência aparece para revisão, sem criar automaticamente outro débito.
6. Quando a fatura estiver emitida, envie o **PDF Itaú** na mesma tela. O app identifica vencimento, emissão, total e limites. Lê cada coluna separadamente, concilia as compras já existentes e inclui os itens ausentes.
7. O app separa o total da fatura atual das parcelas futuras. A soma lida precisa conferir com os totais do PDF; uma leitura incompleta bloqueia a importação.
8. Em **Cartões**, escolha **Mês** e **Ano**, revise eventuais compras provisórias sem correspondência e clique em **Concluir conciliação do mês**. O fechamento exige que os itens conciliados confiram com o PDF e que não haja pendências no mês.

O ano e o mês da fatura são identificados pelo vencimento do PDF. Não é necessário informar um dia para navegar entre os meses. O seletor dos relatórios também usa mês e ano.

### Correspondências para revisão

O app compara origem, conta, sinal, valor, data, descrição e parcela. Ignora acentos, pontuação e diferenças de caixa. Reconhece descrições truncadas quando a correspondência é suficientemente específica.

Quando houver dúvida, escolha uma operação existente, confirme que se trata de uma operação nova ou ignore a linha. Nenhuma sugestão duvidosa é gravada sem essa escolha. Duas linhas não podem ser vinculadas à mesma operação. Os identificadores de todas as fontes conciliadas são guardados, permitindo reenviar CSV, OFX ou PDF sem perder os vínculos.

Se uma compra provisória não constar no PDF do mês, ela não é apagada. Confira sua fatura correta na tela de Cartões. Se um lançamento já conciliado for excluído ou se uma nova compra reabrir o mês, a divergência será sinalizada.

A ausência de uma operação em um CSV posterior não a exclui do histórico. Compras ou estornos precisam estar explicitamente identificados ou ser corrigidos no extrato.

## Cartões, pagamentos e limites

- Os cartões Master/Mastercard Itaú são agrupados. Sem uma fatura PDF, o grupo usa o maior limite cadastrado e o ciclo do primeiro cadastro. Revise cadastros divergentes.
- A fatura PDF fornece uma base de limite com data de fechamento, incluindo o saldo de parcelas futuras. Os lançamentos e pagamentos posteriores atualizam essa base, sem somar novamente as parcelas já incluídas.
- O limite exibido após a importação é uma estimativa baseada na última fatura e nos movimentos registrados; não é uma consulta em tempo real ao banco.
- As situações de ciclo e pagamento são independentes da conciliação: uma fatura pode estar conciliada e continuar a pagar.
- O pagamento anterior impresso no PDF não cria uma nova saída bancária. Registre o pagamento real ou use **Vincular pagamento bancário já importado**, na tela de Cartões. Confira o mês de vencimento pago. Pagamentos parciais são aceitos.
- Compras no dia do fechamento entram, provisoriamente, no ciclo que fecha nesse dia. O PDF confirmado prevalece sobre essa estimativa, inclusive quando a data original da compra difere do ciclo de processamento do banco.
- Compras parceladas manuais usam o valor total e o número de parcelas. Todas comprometem o limite; o valor é distribuído sem perder centavos.
- Use **Estorno no cartão** com a categoria da compra original para reduzir a despesa.

Para nomes antigos, preencha **Outros nomes usados no extrato** no cadastro do cartão, separados por `;`. O único cadastro legado Itaú Personalité também reconhece os nomes Mastercard Itaú para compatibilidade com a versão anterior.

Contas bancárias Itaú são agrupadas nas visualizações. A conciliação também considera agência e conta quando disponíveis, para evitar que duas contas distintas sejam confundidas.

## Extrato: editar categoria e subcategoria

No **Extrato**, clique em **Editar** no próprio card do lançamento. A edição abre sobre a lista, mantendo os filtros e o contexto da compra.

Na opção **Categoria**, selecione a categoria e depois uma subcategoria pertencente a ela. Salve a classificação. O valor, a data e os vínculos da conciliação são preservados. Classificações manuais ficam protegidas das regras automáticas.

É possível criar uma regra de descrição exata ao salvar a edição, para reaproveitar a classificação em importações futuras. A edição única fica indisponível enquanto o lançamento tiver rateio; edite as partes ou remova a divisão primeiro.

## Dividir um lançamento entre categorias

Na janela do lançamento, escolha **Dividir lançamento**. Adicione ou remova linhas e informe categoria, subcategoria e valor de cada parte. Por exemplo, uma compra de R$ 100 pode conter R$ 35 em Saúde e R$ 65 em Alimentação.

A soma precisa ser exatamente igual ao valor original. Combinações de categoria/subcategoria inválidas e valores zerados são bloqueados. O rateio é salvo separadamente: o banco e o cartão continuam com **uma única transação**, e a conciliação continua reconhecendo o valor total.

A DRE, os gastos por categoria e o planejamento consideram as partes. O Fluxo de Caixa e o limite do cartão consideram o lançamento original. O extrato mostra as categorias das partes junto à operação. É possível remover a divisão e manter o original. Divida as compras; o pagamento da fatura deve permanecer único.

## De/Para inteligente

Em **Mais → Regras automáticas**, edite ou adicione regras com:

- expressão, categoria e subcategoria de destino;
- correspondência por **Contém**, **Começa com**, **Exato** ou **Todas as palavras**;
- prioridade numérica: números menores têm precedência;
- filtros opcionais de conta, natureza, categoria e subcategoria de origem;
- ativação ou desativação sem excluir a regra.

A comparação ignora acentos, caixa, pontuação e diferenças de espaços. Em uma mesma prioridade, escopos e expressões mais específicos têm precedência. Se duas regras equivalentes apontarem para destinos distintos, o conflito é sinalizado e a categoria é preservada.

Use **Testar uma descrição** e **Conferir alterações sugeridas no histórico** antes de aplicar. Salve as regras editadas antes de usar **Aplicar regras salvas ao histórico**. Alterações manuais, vínculos de pagamento e rateios são preservados.

O app também sugere regras quando pelo menos duas operações com a mesma descrição e conta recebem a mesma classificação manual. As sugestões só viram regras depois de adicionadas pelo usuário. Essa inteligência é explicável e executada localmente, sem envio dos extratos para um serviço de IA.

## DRE e Fluxo de Caixa

Em **Mais → DRE e Fluxo de Caixa**, selecione mês, ano e relatório.

A DRE gerencial exibe receitas operacionais, despesas líquidas por categoria e resultado. Compras de cartão usam, por padrão, a competência do mês anterior ao vencimento da fatura, inclusive parcelas cuja data original é antiga. O PDF mostra separadamente o vencimento e a competência e permite conferir a competência antes de gravar. A data original continua no histórico. Na leitura, lançamentos de cartão já cadastrados também recebem a competência da fatura correspondente, sem trocar a data original nem os identificadores. Pagamentos bancários continuam no mês da data efetiva. Estornos reduzem despesas; pagamentos de fatura não duplicam a despesa. Resgates e transferências ficam fora do resultado operacional conforme a classificação.

O Fluxo de Caixa usa as datas dos movimentos bancários. Compras no cartão entram no caixa quando a fatura é paga. Informe o saldo bancário anterior ao primeiro lançamento do histórico carregado; o app acumula as movimentações anteriores para calcular a abertura do mês. Datas futuras são projeções. Transferências entre contas só se anulam quando as duas pontas estiverem registradas. Os relatórios permitem exportar CSV.

## Interface consolidada e Manage app

A tela de Membros da família, os filtros por membro e a seleção de titular nos novos registros foram removidos. O histórico e os dados antigos de titular continuam preservados.

O app usa a barra do Streamlit em modo mínimo e injeta a ocultação dos controles administrativos para perfis comuns. Essa é uma configuração visual do app. Elementos externos do portal de hospedagem, quando fora do documento do aplicativo, continuam dependendo da plataforma e das permissões da conta; o CSS do app não controla a página externa.

## Verificação técnica

```powershell
python -m unittest -v test_financeiro test_conciliacao test_relatorios_ptbr test_interface test_inicializacao test_conflitos_vinculo test_pagamentos_ofx
python -m compileall -q .
```

Os testes cobrem ciclos de cartão, conciliação incremental, reimportação e ocorrências repetidas, parcelas futuras, limites oficiais, De/Para, conflitos, proteção de classificações manuais, validação e conservação de valores nos rateios, edição no extrato, fechamento do mês e acesso somente leitura.

Os testes com os três arquivos particulares são executados quando eles estão disponíveis em Downloads; em outras máquinas, são pulados. Os arquivos privados não são necessários para os demais testes. A integração real de Google Sheets/Drive e a exibição em aparelhos físicos precisam ser verificadas na instalação do usuário.
