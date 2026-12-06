-- MySQL >= 8.0.16；在新建空库执行，不删除已有数据。
CREATE TABLE t_user (
  user_id VARCHAR(20) PRIMARY KEY,
  password VARCHAR(255) NOT NULL,
  name VARCHAR(20) NOT NULL,
  role TINYINT NOT NULL DEFAULT 0 CHECK (role IN (0,1)),
  status TINYINT NOT NULL DEFAULT 0 CHECK (status IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE t_category (
  category_id INT AUTO_INCREMENT PRIMARY KEY,
  category_name VARCHAR(50) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE t_book (
  book_id VARCHAR(20) PRIMARY KEY,
  title VARCHAR(100) NOT NULL,
  author VARCHAR(50) NOT NULL,
  category_id INT NULL,
  description TEXT NULL,
  CONSTRAINT fk_book_category FOREIGN KEY (category_id) REFERENCES t_category(category_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE t_book_copy (
  copy_id VARCHAR(20) PRIMARY KEY,
  barcode VARCHAR(30) NOT NULL UNIQUE,
  book_id VARCHAR(20) NOT NULL,
  location VARCHAR(50) NOT NULL,
  status TINYINT NOT NULL DEFAULT 0 CHECK (status IN (0,1,2)),
  INDEX ix_copy_book_status (book_id,status),
  CONSTRAINT fk_copy_book FOREIGN KEY (book_id) REFERENCES t_book(book_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE t_borrow_record (
  record_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id VARCHAR(20) NOT NULL,
  copy_id VARCHAR(20) NOT NULL,
  borrow_date DATE NOT NULL,
  due_date DATE NOT NULL,
  return_date DATE NULL,
  renew_count INT NOT NULL DEFAULT 0 CHECK (renew_count IN (0,1)),
  status TINYINT NOT NULL DEFAULT 0 CHECK (status IN (0,1)),
  CONSTRAINT ck_dates CHECK (due_date >= borrow_date AND (return_date IS NULL OR return_date >= borrow_date)),
  CONSTRAINT ck_return_state CHECK ((status=0 AND return_date IS NULL) OR (status=1 AND return_date IS NOT NULL)),
  INDEX ix_borrow_user (user_id,status,return_date),
  INDEX ix_borrow_copy (copy_id,status,return_date),
  INDEX ix_borrow_overdue (status,due_date),
  CONSTRAINT fk_borrow_user FOREIGN KEY (user_id) REFERENCES t_user(user_id) ON DELETE RESTRICT,
  CONSTRAINT fk_borrow_copy FOREIGN KEY (copy_id) REFERENCES t_book_copy(copy_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE t_fine_record (
  fine_id INT AUTO_INCREMENT PRIMARY KEY,
  record_id INT NOT NULL UNIQUE,
  overdue_days INT NOT NULL CHECK (overdue_days > 0),
  amount DECIMAL(5,2) NOT NULL CHECK (amount > 0),
  is_paid TINYINT NOT NULL DEFAULT 0 CHECK (is_paid IN (0,1)),
  CONSTRAINT fk_fine_borrow FOREIGN KEY (record_id) REFERENCES t_borrow_record(record_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
