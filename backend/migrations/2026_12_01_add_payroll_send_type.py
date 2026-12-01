"""Adiciona o tipo de holerite (11, 31, 32, 91) aos registros de envio.

Os registros existentes são preenchidos a partir do nome do arquivo:
EN_MATRICULA_TIPO_MES_ANO.pdf usa o TIPO do nome; arquivos no formato
legado (MATRICULA_holerite_mes_ano.pdf) são mensais (11).
A migração é idempotente.
"""

import os

from sqlalchemy import create_engine, inspect, text


def run_migration(database_url=None):
    database_url = database_url or os.getenv('DATABASE_URL') or os.getenv('DATABASE_URI')
    if not database_url:
        print('ℹ️  DATABASE_URL não definida; migration de tipo de holerite ignorada')
        return

    engine = create_engine(database_url)
    inspector = inspect(engine)
    if 'payroll_sends' not in set(inspector.get_table_names()):
        return

    columns = {column['name'] for column in inspector.get_columns('payroll_sends')}
    with engine.begin() as conn:
        if 'payroll_type' not in columns:
            conn.execute(text('ALTER TABLE payroll_sends ADD COLUMN payroll_type VARCHAR(4)'))
            print('✅ Coluna payroll_sends.payroll_type adicionada')

        conn.execute(text(
            'CREATE INDEX IF NOT EXISTS ix_payroll_sends_payroll_type ON payroll_sends (payroll_type)'
        ))

        if engine.dialect.name == 'postgresql':
            conn.execute(text(
                "UPDATE payroll_sends "
                "SET payroll_type = substring(file_path from '^EN_.+_([0-9]+)_[0-9]{2}_[0-9]{4}\\.pdf$') "
                "WHERE payroll_type IS NULL "
                "AND file_path ~* '^EN_.+_(11|31|32|91)_[0-9]{2}_[0-9]{4}\\.pdf$'"
            ))
        conn.execute(text(
            "UPDATE payroll_sends SET payroll_type = '11' "
            "WHERE payroll_type IS NULL AND lower(file_path) LIKE '%\\_holerite\\_%' ESCAPE '\\'"
        ))

    print('✅ Migration de tipo de holerite concluída')


if __name__ == '__main__':
    run_migration()
