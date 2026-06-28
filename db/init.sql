CREATE TABLE IF NOT EXISTS emails (
    id SERIAL PRIMARY KEY,
    email TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phone_numbers (
    id SERIAL PRIMARY KEY,
    phone_number TEXT NOT NULL
);

INSERT INTO emails (email) VALUES
    ('test1@example.com'),
    ('admin@mirea.ru');

INSERT INTO phone_numbers (phone_number) VALUES
    ('+7 (900) 123-45-67'),
    ('8 800 555 35 35');

DO
$$
BEGIN
   IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'repl_user') THEN
      CREATE ROLE repl_user WITH REPLICATION LOGIN PASSWORD 'repl_pass';
   END IF;
END
$$;

SELECT pg_create_physical_replication_slot('replica_slot')
WHERE NOT EXISTS (
    SELECT 1 FROM pg_replication_slots WHERE slot_name = 'replica_slot'
);
