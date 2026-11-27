# PyMySQL lets Django talk to MySQL/MariaDB without compiling anything on Windows.
import pymysql
pymysql.version_info = (2, 2, 1, "final", 0)
pymysql.install_as_MySQLdb()
