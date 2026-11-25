# Finanças da Família — cartões, DRE e Fluxo de Caixa

App Streamlit com Google Sheets e Drive. Esta versão foi desenvolvida a partir do ZIP recebido e mantém as telas e integrações existentes.

## Executar no Windows

Na pasta do projeto:

```powershell
python -m pip install -r requirements.txt
Copy-Item .streamlit/secrets.toml.example .streamlit/secrets.toml
# Preencha os dados reais em .streamlit/secrets.toml.
python -m streamlit run app.py
```

Também é possível abrir `iniciar.bat` depois de instalar as dependências. Em uma instalação existente, mantenha seu arquivo de secrets. No Streamlit Community Cloud, atualize os arquivos do projeto, as dependências e os secrets do aplicativo.

Compartilhe a planilha com o e-mail da conta de serviço. Habilite Google Sheets API e Drive API no projeto do Google. O campo `drive_folder_id` é opcional para os cálculos; seu uso é necessário para arquivar os arquivos importados. O aplicativo mantém os avisos para limitações de cota do Drive.

A autenticação original foi preservada. Em uma instalação nova, o código original cria o usuário inicial Edriano; altere a senha em Mais → Conta e acessos antes de disponibilizar o aplicativo.

## Cartões e faturas

Acesse **Mais → Cartões de crédito**, ou **Acompanhar e pagar faturas** no início.

- O seletor de mês representa o **mês de vencimento** da fatura.
- Cada cartão mostra fatura, pagamentos, valor restante, limite comprometido e disponível.
- Estados: futura, aberta, fecha hoje, fechada, vencida e paga. Os dias são ajustados para meses curtos, inclusive fevereiro.
- Compras até o dia do fechamento, inclusive, entram na fatura que fecha nesse dia. Compras posteriores entram no próximo ciclo. Se o vencimento for anterior ou igual ao dia do fechamento, o vencimento ocorre no mês seguinte ao fechamento.
- Compra parcelada: informe o **valor total** e a quantidade de parcelas. O total inteiro compromete o limite; as parcelas distribuem o gasto nos meses seguintes, sem perder centavos.
- Estorno: registre como estorno no cartão, usando a categoria original da compra. Ele reduz a despesa e recompõe o limite.
- Pagamento: escolha a conta bancária e o mês de vencimento da fatura paga. A operação gera uma única saída bancária e recompõe o limite. Pagamentos parciais são aceitos.
- Se o pagamento já veio no extrato, use **Vincular pagamento bancário já importado**, em vez de registrar outro débito. O vínculo atualiza a linha existente.
- Para desfazer um vínculo, retire a categoria Pagamento de fatura no editor do extrato. Para corrigir cartão ou mês pagos, vincule novamente a mesma linha.

O limite é calculado sobre **todos os lançamentos conhecidos**, inclusive parcelas futuras, menos estornos e pagamentos realizados. Para obter um limite fiel ao banco, importe as compras e vincule os pagamentos históricos correspondentes. Sem esse histórico, dívidas antigas continuam aparecendo em aberto. Juros ou encargos precisam estar lançados. Pagamentos acima do valor da fatura recompõem o limite até o máximo cadastrado; a distribuição de créditos entre faturas deve ser conciliada com o banco.

### Agrupamento Itaú

- Nomes com Itaú/Itáu e Master/Mastercard são agrupados em **Master Itaú**.
- O grupo utiliza **um limite compartilhado**, considerando o maior limite cadastrado; fechamento e vencimento vêm do primeiro cadastro do grupo. Revise esses dados em Cadastro dos cartões se existirem informações divergentes.
- Outros nomes podem ser vinculados no cadastro pelo campo **Outros nomes usados no extrato**, separados por `;`. Isso preserva os nomes originais dos lançamentos.
- Contas bancárias do Itaú são agrupadas como **Conta Itaú** nos gráficos por conta e no Fluxo de Caixa. Cartões cadastrados e nomes vinculados a eles ficam separados das contas bancárias.
- Use um nome bancário distinto do nome do cartão. O cadastro legado `Itaú Personalité` é tratado como cartão se estiver na aba Cartoes. Para o banco, use `Conta Itaú`.
- O agrupamento consolida a visualização; não apaga lançamentos ou contas e não remove possíveis transações duplicadas já existentes.

### Importar fatura

Em **Lançar → Importar arquivo**, escolha a origem Conta bancária ou Cartão de crédito. Para cartão, selecione um cartão cadastrado.

Marque **Arquivo corresponde a uma fatura específica** e escolha o mês de vencimento quando importar PDF ou extrato de uma fatura já emitida. Isso evita atribuir parcelas ao mês antigo da compra. Desmarque para um extrato de compras cuja fatura deve ser calculada pela data de cada operação.

O leitor de PDF existente continua dependendo da estrutura textual do arquivo. Revise os lançamentos antes de gravar; arquivos digitalizados sem texto exigem conversão externa.

## DRE

Em **Mais → DRE e Fluxo de Caixa**, selecione DRE, mês e membro.

DRE gerencial familiar por competência (`mes_ref`): receitas operacionais, despesas líquidas por categoria e resultado operacional. Estornos em cartões reduzem as despesas, em vez de aumentar receitas. Pagamentos de fatura ficam fora da DRE, pois as compras já representam as despesas. Transferências e resgates ficam fora do resultado operacional segundo as regras de classificação do aplicativo. Revise a classificação de lançamentos ambíguos em Extrato.

## Fluxo de Caixa

No mesmo menu, selecione Fluxo de Caixa.

Mostra saldo inicial do mês, entradas, saídas, saldo final, curva diária e movimento por conta. Usa a data dos movimentos bancários: a compra no cartão não movimenta caixa; o pagamento da fatura movimenta.

Informe o saldo bancário anterior ao **primeiro lançamento do histórico carregado**, e não o saldo no início do mês selecionado. O sistema acumula os movimentos anteriores para obter a abertura do mês. Com filtro de membro, informe o saldo inicial correspondente ao recorte.

Lançamentos bancários com datas futuras são considerados projeções. Faturas ainda não pagas são acompanhadas na tela de cartões e não entram automaticamente como saídas realizadas no caixa. Transferências internas só se anulam no consolidado quando as duas pontas estiverem registradas. Ambos os relatórios permitem exportar CSV.

## Dados e atualização da planilha

O ZIP não contém dados financeiros nem credenciais reais. Não foi feita conexão com a planilha do usuário durante o desenvolvimento.

Na primeira execução conectada, a rotina de migração existente adiciona:

- `cartao_fatura` e `mes_fatura` na aba Lancamentos;
- `aliases` na aba Cartoes.

As colunas anteriores são preservadas, e vínculos novos são mantidos nas rotinas de salvar e editar lançamentos. Faça uma cópia da planilha antes de atualizar a instalação, pois a migração existente regrava os cabeçalhos e as linhas da aba para adequar o esquema.

## Verificação

```powershell
python -m unittest -v test_financeiro test_interface
python -m compileall -q .
```

Os testes usam dados simulados e Google Sheets substituído por mocks: ciclos de fatura, virada de ano e fevereiro, agrupamento Itaú, limite compartilhado, parcelas futuras, estornos, pagamentos parciais e totais, vínculos, DRE, caixa, persistência das colunas novas, navegação, formulários e perfil somente leitura. A integração real com Google Sheets/Drive e o layout em dispositivos físicos precisam ser conferidos na instalação do usuário.

## Estrutura

- `app.py`: telas existentes, navegação e integração das novas telas.
- `financeiro.py`: ciclos, agrupamento, faturas, DRE e caixa.
- `telas_financeiras.py`: formulários e relatórios responsivos.
- `google_services.py`: persistência e migração no Google Sheets.
- `parsers.py`: leitores e classificação de movimentos.
- `assets/`: identidade visual e adaptações para celular.
- `.streamlit/`: tema e exemplo de credenciais.
