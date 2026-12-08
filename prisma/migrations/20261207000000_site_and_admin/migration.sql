-- Administrator flag and the public contact form.
ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT false;

CREATE TABLE contact_messages (
    id VARCHAR(32) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(320) NOT NULL,
    organisation VARCHAR(160),
    topic VARCHAR(30) NOT NULL,
    message TEXT NOT NULL,
    CONSTRAINT contact_messages_pkey PRIMARY KEY (id)
);

CREATE INDEX contact_messages_created_at_idx ON contact_messages (created_at);
