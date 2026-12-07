-- Initial schema.

CREATE TABLE audit_log (
    user_id VARCHAR(32), 
    project_id VARCHAR(32), 
    action VARCHAR(60) NOT NULL, 
    detail VARCHAR(300) NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT audit_log_pkey PRIMARY KEY (id)
);

CREATE INDEX audit_log_project_id_idx ON audit_log (project_id);

CREATE INDEX audit_log_user_id_idx ON audit_log (user_id);

CREATE TABLE projects (
    name VARCHAR(120) NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT projects_pkey PRIMARY KEY (id)
);

CREATE TABLE users (
    email VARCHAR(320) NOT NULL, 
    password_hash VARCHAR(200) NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT users_pkey PRIMARY KEY (id), 
    CONSTRAINT users_email_key UNIQUE (email)
);

CREATE TABLE connections (
    project_id VARCHAR(32) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    kind VARCHAR(12) NOT NULL, 
    host VARCHAR(255) NOT NULL, 
    port INTEGER NOT NULL, 
    database VARCHAR(120) NOT NULL, 
    username VARCHAR(120) NOT NULL, 
    password_encrypted TEXT NOT NULL, 
    use_tls BOOLEAN NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT connections_pkey PRIMARY KEY (id), 
    CONSTRAINT connections_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX connections_project_id_idx ON connections (project_id);

CREATE TABLE dataset_versions (
    project_id VARCHAR(32) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    number INTEGER NOT NULL, 
    storage_key VARCHAR(200) NOT NULL, 
    rows INTEGER NOT NULL, 
    columns JSONB NOT NULL, 
    parent_id VARCHAR(32), 
    pipeline JSONB, 
    source VARCHAR(300), 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT dataset_versions_pkey PRIMARY KEY (id), 
    CONSTRAINT dataset_versions_project_id_name_number_key UNIQUE (project_id, name, number), 
    CONSTRAINT dataset_versions_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX dataset_versions_project_id_idx ON dataset_versions (project_id);

CREATE TABLE jobs (
    project_id VARCHAR(32) NOT NULL, 
    kind VARCHAR(10) NOT NULL, 
    status VARCHAR(10) NOT NULL, 
    request JSONB NOT NULL, 
    error TEXT, 
    result_version_id VARCHAR(32), 
    result_model_id VARCHAR(32), 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT jobs_pkey PRIMARY KEY (id), 
    CONSTRAINT jobs_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX jobs_project_id_idx ON jobs (project_id);

CREATE TABLE memberships (
    project_id VARCHAR(32) NOT NULL, 
    user_id VARCHAR(32) NOT NULL, 
    role VARCHAR(10) NOT NULL, 
    CONSTRAINT memberships_pkey PRIMARY KEY (project_id, user_id), 
    CONSTRAINT memberships_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE, 
    CONSTRAINT memberships_user_id_fkey FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX memberships_user_id_idx ON memberships (user_id);

CREATE TABLE pipelines (
    project_id VARCHAR(32) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    definition JSONB NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pipelines_pkey PRIMARY KEY (id), 
    CONSTRAINT pipelines_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX pipelines_project_id_idx ON pipelines (project_id);

CREATE TABLE charts (
    project_id VARCHAR(32) NOT NULL, 
    version_id VARCHAR(32) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    spec JSONB NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT charts_pkey PRIMARY KEY (id), 
    CONSTRAINT charts_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE, 
    CONSTRAINT charts_version_id_fkey FOREIGN KEY(version_id) REFERENCES dataset_versions (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX charts_project_id_idx ON charts (project_id);

CREATE INDEX charts_version_id_idx ON charts (version_id);

CREATE TABLE comments (
    project_id VARCHAR(32) NOT NULL, 
    user_id VARCHAR(32) NOT NULL, 
    version_id VARCHAR(32), 
    body TEXT NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT comments_pkey PRIMARY KEY (id), 
    CONSTRAINT comments_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE, 
    CONSTRAINT comments_user_id_fkey FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE, 
    CONSTRAINT comments_version_id_fkey FOREIGN KEY(version_id) REFERENCES dataset_versions (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX comments_project_id_idx ON comments (project_id);

CREATE INDEX comments_user_id_idx ON comments (user_id);

CREATE INDEX comments_version_id_idx ON comments (version_id);

CREATE TABLE ml_models (
    project_id VARCHAR(32) NOT NULL, 
    version_id VARCHAR(32) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    number INTEGER NOT NULL, 
    task VARCHAR(20) NOT NULL, 
    algorithm VARCHAR(40) NOT NULL, 
    target VARCHAR(200), 
    features JSONB NOT NULL, 
    report JSONB NOT NULL, 
    artifact_key VARCHAR(200), 
    stage VARCHAR(12) NOT NULL, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT ml_models_pkey PRIMARY KEY (id), 
    CONSTRAINT ml_models_project_id_name_number_key UNIQUE (project_id, name, number), 
    CONSTRAINT ml_models_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE, 
    CONSTRAINT ml_models_version_id_fkey FOREIGN KEY(version_id) REFERENCES dataset_versions (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX ml_models_project_id_idx ON ml_models (project_id);

CREATE INDEX ml_models_version_id_idx ON ml_models (version_id);

CREATE TABLE schedules (
    project_id VARCHAR(32) NOT NULL, 
    created_by VARCHAR(32) NOT NULL, 
    connection_id VARCHAR(32), 
    name VARCHAR(120) NOT NULL, 
    query TEXT, 
    source_name VARCHAR(120), 
    output_name VARCHAR(120) NOT NULL, 
    pipeline JSONB NOT NULL, 
    interval_minutes INTEGER NOT NULL, 
    next_run_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    enabled BOOLEAN NOT NULL, 
    last_status TEXT, 
    id VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT schedules_pkey PRIMARY KEY (id), 
    CONSTRAINT schedules_project_id_fkey FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE ON UPDATE CASCADE, 
    CONSTRAINT schedules_created_by_fkey FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE, 
    CONSTRAINT schedules_connection_id_fkey FOREIGN KEY(connection_id) REFERENCES connections (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX schedules_connection_id_idx ON schedules (connection_id);

CREATE INDEX schedules_created_by_idx ON schedules (created_by);

CREATE INDEX schedules_next_run_at_idx ON schedules (next_run_at);

CREATE INDEX schedules_project_id_idx ON schedules (project_id);
