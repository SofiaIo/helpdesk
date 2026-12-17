CREATE TABLE IF NOT EXISTS users (
    id            bigserial PRIMARY KEY,
    login         varchar(64)  NOT NULL UNIQUE,
    full_name     varchar(128) NOT NULL,
    password_hash varchar(200) NOT NULL,
    is_staff      boolean      NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS categories (
    id                    bigserial PRIMARY KEY,
    name                  varchar(100) NOT NULL,
    reaction_norm_minutes integer      NOT NULL CHECK (reaction_norm_minutes > 0)
);

CREATE TABLE IF NOT EXISTS tickets (
    id          bigserial PRIMARY KEY,
    title       varchar(200) NOT NULL,
    body        text         NOT NULL,
    status      varchar(16)  NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'in_progress', 'closed')),
    category_id bigint       NOT NULL REFERENCES categories (id),
    author_id   bigint       NOT NULL REFERENCES users (id),
    created_at  timestamptz  NOT NULL,
    closed_at   timestamptz
);

CREATE TABLE IF NOT EXISTS comments (
    id         bigserial PRIMARY KEY,
    ticket_id  bigint      NOT NULL REFERENCES tickets (id),
    author_id  bigint      NOT NULL REFERENCES users (id),
    body       text        NOT NULL,
    created_at timestamptz NOT NULL
);
