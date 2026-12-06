from app.repositories.base import one

CHECKS = {
    "duplicate_active": """SELECT COUNT(*) AS n FROM (SELECT copy_id FROM t_borrow_record
        WHERE status=0 AND return_date IS NULL GROUP BY copy_id HAVING COUNT(*)>1) x""",
    "active_without_borrowed_copy": """SELECT COUNT(*) AS n FROM t_borrow_record r JOIN t_book_copy c
        ON c.copy_id=r.copy_id WHERE r.status=0 AND (r.return_date IS NOT NULL OR c.status<>1)""",
    "borrowed_without_active": """SELECT COUNT(*) AS n FROM t_book_copy c WHERE c.status=1
        AND NOT EXISTS (SELECT 1 FROM t_borrow_record r WHERE r.copy_id=c.copy_id AND r.status=0 AND r.return_date IS NULL)""",
    "invalid_record": """SELECT COUNT(*) AS n FROM t_borrow_record WHERE renew_count NOT IN (0,1)
        OR (status=0 AND return_date IS NOT NULL) OR (status=1 AND return_date IS NULL)""",
    "invalid_fine": """SELECT COUNT(*) AS n FROM t_fine_record f JOIN t_borrow_record r ON r.record_id=f.record_id
        WHERE r.status<>1 OR r.return_date IS NULL OR r.return_date<=r.due_date
        OR f.overdue_days<>DATEDIFF(r.return_date,r.due_date) OR f.amount<>f.overdue_days*0.10""",
}


def check_invariants(conn):
    return {name: one(conn, sql)["n"] for name, sql in CHECKS.items()}
