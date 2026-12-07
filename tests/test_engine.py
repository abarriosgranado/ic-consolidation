from decimal import Decimal
from engine import amount, transform, journal_csv, parse_trial_balance


def test_amount_european_formats():
    assert amount('1.234,56') == Decimal('1234.56')
    assert amount('(100,25)') == Decimal('-100.25')


def test_journal_balances_and_aggregates():
    rows=[['430', '100', '0'],['431','200','0'],['700','0','300']]
    result=transform(rows,{'account':0,'debit':1,'credit':2},{'430':'12100','431':'12100','700':'41000'},'debit_credit')
    assert result['valid']
    assert result['debit']==result['credit']=='300.00'
    assert result['journal']==[{'account':'12100','debit':'300.00','credit':'0'},{'account':'41000','debit':'0','credit':'300.00'}]
    csv=journal_csv(result['journal'],'2026-10','ES01').decode('utf-8-sig')
    assert 'Subsidiary,Account,Debit,Credit' in csv


def test_unmapped_account_blocks_export():
    result=transform([['100','10'],['200','-10']],{'account':0,'signed':1},{'100':'G100'},'signed')
    assert not result['valid']
    assert any('unmapped' in e for e in result['errors'])


def test_unbalanced_blocks_export():
    result=transform([['100','10']],{'account':0,'signed':1},{'100':'G100'},'signed')
    assert not result['valid']


def test_xlsx_parse():
    from io import BytesIO
    from openpyxl import Workbook
    b=BytesIO(); w=Workbook(); w.active.append(['Cuenta','Debe','Haber']);w.active.append(['100',100,0]);w.save(b)
    sheets,headers,rows=parse_trial_balance(b.getvalue(),'trial.xlsx')
    assert headers==['Cuenta','Debe','Haber']
    assert rows==[['100',100,0]]
