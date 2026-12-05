--
-- PostgreSQL database dump
--

\restrict wOvTDP4P2i7ltPx5HhJRtOIt4IJdW5wOFU7WYCjSo1RobNJR9r437MshMtBasC6

-- Dumped from database version 16.14 (Debian 16.14-1.pgdg13+1)
-- Dumped by pg_dump version 16.14 (Debian 16.14-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


ALTER TABLE public.alembic_version OWNER TO testarray;

--
-- Name: attachments; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.attachments (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    description character varying(512),
    execution_id integer NOT NULL,
    uploaded_by integer NOT NULL,
    edited_by integer,
    original_filename character varying(255) NOT NULL,
    relative_path character varying(512) NOT NULL,
    uploaded_at timestamp with time zone DEFAULT now(),
    edited_at timestamp with time zone,
    attached_sequence integer NOT NULL,
    CONSTRAINT ck_attachment_attached_sequence CHECK ((attached_sequence > 0))
);


ALTER TABLE public.attachments OWNER TO testarray;

--
-- Name: attachments_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.attachments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.attachments_id_seq OWNER TO testarray;

--
-- Name: attachments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.attachments_id_seq OWNED BY public.attachments.id;


--
-- Name: categories; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.categories (
    id integer NOT NULL,
    test_suite_id integer NOT NULL,
    name character varying(255) NOT NULL
);


ALTER TABLE public.categories OWNER TO testarray;

--
-- Name: categories_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.categories_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.categories_id_seq OWNER TO testarray;

--
-- Name: categories_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.categories_id_seq OWNED BY public.categories.id;


--
-- Name: clients; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.clients (
    id integer NOT NULL,
    name character varying(255) NOT NULL
);


ALTER TABLE public.clients OWNER TO testarray;

--
-- Name: clients_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.clients_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.clients_id_seq OWNER TO testarray;

--
-- Name: clients_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.clients_id_seq OWNED BY public.clients.id;


--
-- Name: environment_shapes; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.environment_shapes (
    id integer NOT NULL,
    environment_shape jsonb NOT NULL
);


ALTER TABLE public.environment_shapes OWNER TO testarray;

--
-- Name: environment_shapes_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.environment_shapes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.environment_shapes_id_seq OWNER TO testarray;

--
-- Name: environment_shapes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.environment_shapes_id_seq OWNED BY public.environment_shapes.id;


--
-- Name: execution_relationship_types; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.execution_relationship_types (
    id integer NOT NULL,
    name character varying(255) NOT NULL
);


ALTER TABLE public.execution_relationship_types OWNER TO testarray;

--
-- Name: execution_relationship_types_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.execution_relationship_types_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.execution_relationship_types_id_seq OWNER TO testarray;

--
-- Name: execution_relationship_types_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.execution_relationship_types_id_seq OWNED BY public.execution_relationship_types.id;


--
-- Name: execution_relationships; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.execution_relationships (
    id integer NOT NULL,
    execution_id integer NOT NULL,
    related_execution_id integer NOT NULL,
    relation_type_id integer NOT NULL
);


ALTER TABLE public.execution_relationships OWNER TO testarray;

--
-- Name: execution_relationships_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.execution_relationships_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.execution_relationships_id_seq OWNER TO testarray;

--
-- Name: execution_relationships_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.execution_relationships_id_seq OWNED BY public.execution_relationships.id;


--
-- Name: execution_revisions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.execution_revisions (
    id integer NOT NULL,
    execution_id integer NOT NULL,
    revision_number integer NOT NULL,
    timeline_sequence integer NOT NULL,
    action character varying(32) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by integer NOT NULL,
    assigned_to integer,
    started_at timestamp with time zone,
    started_by integer,
    completed_at timestamp with time zone,
    completed_by integer,
    status_id integer,
    actual_result text,
    environment jsonb,
    valid boolean DEFAULT true NOT NULL,
    CONSTRAINT ck_execution_revision_number CHECK ((revision_number > 0)),
    CONSTRAINT ck_execution_revision_timeline_sequence CHECK ((timeline_sequence > 0))
);


ALTER TABLE public.execution_revisions OWNER TO testarray;

--
-- Name: execution_revisions_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.execution_revisions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.execution_revisions_id_seq OWNER TO testarray;

--
-- Name: execution_revisions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.execution_revisions_id_seq OWNED BY public.execution_revisions.id;


--
-- Name: executions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.executions (
    id integer NOT NULL,
    run_id integer NOT NULL,
    test_case_version_id integer NOT NULL,
    created_by integer NOT NULL,
    timeline_sequence integer DEFAULT 0 NOT NULL
);


ALTER TABLE public.executions OWNER TO testarray;

--
-- Name: executions_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.executions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.executions_id_seq OWNER TO testarray;

--
-- Name: executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.executions_id_seq OWNED BY public.executions.id;


--
-- Name: group_permissions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.group_permissions (
    group_id integer NOT NULL,
    permission_id integer NOT NULL
);


ALTER TABLE public.group_permissions OWNER TO testarray;

--
-- Name: groups_members; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.groups_members (
    group_id integer NOT NULL,
    user_id integer NOT NULL
);


ALTER TABLE public.groups_members OWNER TO testarray;

--
-- Name: platform_permissions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.platform_permissions (
    id integer NOT NULL,
    code character varying(100) NOT NULL,
    description character varying(255) NOT NULL
);


ALTER TABLE public.platform_permissions OWNER TO testarray;

--
-- Name: platform_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.platform_permissions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.platform_permissions_id_seq OWNER TO testarray;

--
-- Name: platform_permissions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.platform_permissions_id_seq OWNED BY public.platform_permissions.id;


--
-- Name: project_members; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.project_members (
    project_id integer NOT NULL,
    user_id integer NOT NULL,
    role_id integer NOT NULL
);


ALTER TABLE public.project_members OWNER TO testarray;

--
-- Name: project_permissions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.project_permissions (
    id integer NOT NULL,
    code character varying(100) NOT NULL,
    description character varying(255) NOT NULL
);


ALTER TABLE public.project_permissions OWNER TO testarray;

--
-- Name: project_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.project_permissions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.project_permissions_id_seq OWNER TO testarray;

--
-- Name: project_permissions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.project_permissions_id_seq OWNED BY public.project_permissions.id;


--
-- Name: project_role_permissions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.project_role_permissions (
    role_id integer NOT NULL,
    permission_id integer NOT NULL
);


ALTER TABLE public.project_role_permissions OWNER TO testarray;

--
-- Name: project_roles; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.project_roles (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    description text,
    rank integer NOT NULL
);


ALTER TABLE public.project_roles OWNER TO testarray;

--
-- Name: project_roles_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.project_roles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.project_roles_id_seq OWNER TO testarray;

--
-- Name: project_roles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.project_roles_id_seq OWNED BY public.project_roles.id;


--
-- Name: projects; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.projects (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    client_id integer NOT NULL,
    creator_id integer NOT NULL
);


ALTER TABLE public.projects OWNER TO testarray;

--
-- Name: projects_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.projects_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.projects_id_seq OWNER TO testarray;

--
-- Name: projects_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.projects_id_seq OWNED BY public.projects.id;


--
-- Name: request_events; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.request_events (
    request_id character varying(36) NOT NULL,
    occurred_at timestamp with time zone NOT NULL,
    method character varying(10) NOT NULL,
    route character varying(512) NOT NULL,
    status_code integer NOT NULL,
    duration_ms double precision NOT NULL,
    logger_duration_ms double precision NOT NULL,
    session_id integer
);


ALTER TABLE public.request_events OWNER TO testarray;

--
-- Name: runs; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.runs (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    started_at timestamp with time zone,
    done_at timestamp with time zone,
    created_by integer NOT NULL,
    started_by integer,
    done_by integer,
    project_id integer NOT NULL
);


ALTER TABLE public.runs OWNER TO testarray;

--
-- Name: runs_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.runs_id_seq OWNER TO testarray;

--
-- Name: runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.runs_id_seq OWNED BY public.runs.id;


--
-- Name: sessions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.sessions (
    id integer NOT NULL,
    user_id integer NOT NULL,
    token character varying(64) NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    expires_at timestamp with time zone NOT NULL,
    ended_at timestamp with time zone DEFAULT now() NOT NULL,
    user_agent character varying(255),
    ip_address character varying(64)
);


ALTER TABLE public.sessions OWNER TO testarray;

--
-- Name: sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.sessions_id_seq OWNER TO testarray;

--
-- Name: sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.sessions_id_seq OWNED BY public.sessions.id;


--
-- Name: status_sets; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.status_sets (
    id integer NOT NULL,
    name character varying(255) NOT NULL
);


ALTER TABLE public.status_sets OWNER TO testarray;

--
-- Name: status_sets_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.status_sets_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.status_sets_id_seq OWNER TO testarray;

--
-- Name: status_sets_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.status_sets_id_seq OWNED BY public.status_sets.id;


--
-- Name: statuses; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.statuses (
    id integer NOT NULL,
    status_set_id integer NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    background_color character varying(7),
    detail_color character varying(7)
);


ALTER TABLE public.statuses OWNER TO testarray;

--
-- Name: statuses_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.statuses_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.statuses_id_seq OWNER TO testarray;

--
-- Name: statuses_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.statuses_id_seq OWNED BY public.statuses.id;


--
-- Name: test_case_versions; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.test_case_versions (
    id integer NOT NULL,
    test_case_id integer NOT NULL,
    created_by integer NOT NULL,
    status_set_id integer NOT NULL,
    environment_shape_id integer,
    release_ready boolean,
    parent_version_id integer,
    copied_from_version_id integer,
    name character varying,
    description text,
    steps text,
    expected_result text,
    created_at timestamp with time zone DEFAULT now()
);


ALTER TABLE public.test_case_versions OWNER TO testarray;

--
-- Name: test_case_versions_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.test_case_versions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.test_case_versions_id_seq OWNER TO testarray;

--
-- Name: test_case_versions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.test_case_versions_id_seq OWNED BY public.test_case_versions.id;


--
-- Name: test_cases; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.test_cases (
    id integer NOT NULL,
    category_id integer NOT NULL
);


ALTER TABLE public.test_cases OWNER TO testarray;

--
-- Name: test_cases_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.test_cases_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.test_cases_id_seq OWNER TO testarray;

--
-- Name: test_cases_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.test_cases_id_seq OWNED BY public.test_cases.id;


--
-- Name: test_suites; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.test_suites (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    project_id integer,
    active boolean DEFAULT true NOT NULL,
    creator_id integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.test_suites OWNER TO testarray;

--
-- Name: test_suites_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.test_suites_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.test_suites_id_seq OWNER TO testarray;

--
-- Name: test_suites_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.test_suites_id_seq OWNED BY public.test_suites.id;


--
-- Name: user_groups; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.user_groups (
    id integer NOT NULL,
    created_by_id integer,
    name character varying(255) NOT NULL
);


ALTER TABLE public.user_groups OWNER TO testarray;

--
-- Name: user_groups_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.user_groups_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.user_groups_id_seq OWNER TO testarray;

--
-- Name: user_groups_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.user_groups_id_seq OWNED BY public.user_groups.id;


--
-- Name: users; Type: TABLE; Schema: public; Owner: testarray
--

CREATE TABLE public.users (
    id integer NOT NULL,
    first_name character varying(255) NOT NULL,
    last_name character varying(255) NOT NULL,
    email character varying(255) NOT NULL,
    password character varying(255),
    active boolean,
    created_at timestamp with time zone DEFAULT now(),
    last_login_at timestamp with time zone
);


ALTER TABLE public.users OWNER TO testarray;

--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: testarray
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.users_id_seq OWNER TO testarray;

--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testarray
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: attachments id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.attachments ALTER COLUMN id SET DEFAULT nextval('public.attachments_id_seq'::regclass);


--
-- Name: categories id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.categories ALTER COLUMN id SET DEFAULT nextval('public.categories_id_seq'::regclass);


--
-- Name: clients id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.clients ALTER COLUMN id SET DEFAULT nextval('public.clients_id_seq'::regclass);


--
-- Name: environment_shapes id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.environment_shapes ALTER COLUMN id SET DEFAULT nextval('public.environment_shapes_id_seq'::regclass);


--
-- Name: execution_relationship_types id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationship_types ALTER COLUMN id SET DEFAULT nextval('public.execution_relationship_types_id_seq'::regclass);


--
-- Name: execution_relationships id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationships ALTER COLUMN id SET DEFAULT nextval('public.execution_relationships_id_seq'::regclass);


--
-- Name: execution_revisions id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions ALTER COLUMN id SET DEFAULT nextval('public.execution_revisions_id_seq'::regclass);


--
-- Name: executions id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.executions ALTER COLUMN id SET DEFAULT nextval('public.executions_id_seq'::regclass);


--
-- Name: platform_permissions id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.platform_permissions ALTER COLUMN id SET DEFAULT nextval('public.platform_permissions_id_seq'::regclass);


--
-- Name: project_permissions id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_permissions ALTER COLUMN id SET DEFAULT nextval('public.project_permissions_id_seq'::regclass);


--
-- Name: project_roles id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_roles ALTER COLUMN id SET DEFAULT nextval('public.project_roles_id_seq'::regclass);


--
-- Name: projects id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.projects ALTER COLUMN id SET DEFAULT nextval('public.projects_id_seq'::regclass);


--
-- Name: runs id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.runs ALTER COLUMN id SET DEFAULT nextval('public.runs_id_seq'::regclass);


--
-- Name: sessions id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.sessions ALTER COLUMN id SET DEFAULT nextval('public.sessions_id_seq'::regclass);


--
-- Name: status_sets id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.status_sets ALTER COLUMN id SET DEFAULT nextval('public.status_sets_id_seq'::regclass);


--
-- Name: statuses id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.statuses ALTER COLUMN id SET DEFAULT nextval('public.statuses_id_seq'::regclass);


--
-- Name: test_case_versions id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions ALTER COLUMN id SET DEFAULT nextval('public.test_case_versions_id_seq'::regclass);


--
-- Name: test_cases id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_cases ALTER COLUMN id SET DEFAULT nextval('public.test_cases_id_seq'::regclass);


--
-- Name: test_suites id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_suites ALTER COLUMN id SET DEFAULT nextval('public.test_suites_id_seq'::regclass);


--
-- Name: user_groups id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.user_groups ALTER COLUMN id SET DEFAULT nextval('public.user_groups_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: attachments attachment_relative_path_unique; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachment_relative_path_unique UNIQUE (relative_path);


--
-- Name: attachments attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_pkey PRIMARY KEY (id);


--
-- Name: categories categories_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_pkey PRIMARY KEY (id);


--
-- Name: categories category_suite_name_unique; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT category_suite_name_unique UNIQUE (test_suite_id, name);


--
-- Name: clients clients_name_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.clients
    ADD CONSTRAINT clients_name_key UNIQUE (name);


--
-- Name: clients clients_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.clients
    ADD CONSTRAINT clients_pkey PRIMARY KEY (id);


--
-- Name: environment_shapes environment_shapes_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.environment_shapes
    ADD CONSTRAINT environment_shapes_pkey PRIMARY KEY (id);


--
-- Name: execution_relationship_types execution_relationship_types_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationship_types
    ADD CONSTRAINT execution_relationship_types_pkey PRIMARY KEY (id);


--
-- Name: execution_relationships execution_relationships_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationships
    ADD CONSTRAINT execution_relationships_pkey PRIMARY KEY (id);


--
-- Name: execution_revisions execution_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT execution_revisions_pkey PRIMARY KEY (id);


--
-- Name: executions executions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.executions
    ADD CONSTRAINT executions_pkey PRIMARY KEY (id);


--
-- Name: group_permissions group_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.group_permissions
    ADD CONSTRAINT group_permissions_pkey PRIMARY KEY (group_id, permission_id);


--
-- Name: groups_members groups_members_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.groups_members
    ADD CONSTRAINT groups_members_pkey PRIMARY KEY (group_id, user_id);


--
-- Name: platform_permissions platform_permissions_code_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.platform_permissions
    ADD CONSTRAINT platform_permissions_code_key UNIQUE (code);


--
-- Name: platform_permissions platform_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.platform_permissions
    ADD CONSTRAINT platform_permissions_pkey PRIMARY KEY (id);


--
-- Name: project_members project_members_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_pkey PRIMARY KEY (project_id, user_id, role_id);


--
-- Name: project_permissions project_permissions_code_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_permissions
    ADD CONSTRAINT project_permissions_code_key UNIQUE (code);


--
-- Name: project_permissions project_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_permissions
    ADD CONSTRAINT project_permissions_pkey PRIMARY KEY (id);


--
-- Name: project_role_permissions project_role_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_role_permissions
    ADD CONSTRAINT project_role_permissions_pkey PRIMARY KEY (role_id, permission_id);


--
-- Name: project_roles project_roles_name_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_roles
    ADD CONSTRAINT project_roles_name_key UNIQUE (name);


--
-- Name: project_roles project_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_roles
    ADD CONSTRAINT project_roles_pkey PRIMARY KEY (id);


--
-- Name: projects projects_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_pkey PRIMARY KEY (id);


--
-- Name: request_events request_events_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.request_events
    ADD CONSTRAINT request_events_pkey PRIMARY KEY (request_id);


--
-- Name: runs runs_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.runs
    ADD CONSTRAINT runs_pkey PRIMARY KEY (id);


--
-- Name: sessions sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_pkey PRIMARY KEY (id);


--
-- Name: sessions sessions_token_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_token_key UNIQUE (token);


--
-- Name: status_sets status_sets_name_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.status_sets
    ADD CONSTRAINT status_sets_name_key UNIQUE (name);


--
-- Name: status_sets status_sets_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.status_sets
    ADD CONSTRAINT status_sets_pkey PRIMARY KEY (id);


--
-- Name: statuses statuses_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.statuses
    ADD CONSTRAINT statuses_pkey PRIMARY KEY (id);


--
-- Name: test_case_versions test_case_version_case_id_unique; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_version_case_id_unique UNIQUE (test_case_id, id);


--
-- Name: test_case_versions test_case_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_versions_pkey PRIMARY KEY (id);


--
-- Name: test_cases test_cases_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_cases
    ADD CONSTRAINT test_cases_pkey PRIMARY KEY (id);


--
-- Name: test_suites test_suites_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_suites
    ADD CONSTRAINT test_suites_pkey PRIMARY KEY (id);


--
-- Name: execution_relationships unique_execution_rel; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationships
    ADD CONSTRAINT unique_execution_rel UNIQUE (execution_id, related_execution_id);


--
-- Name: attachments uq_attachment_execution_timeline_sequence; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT uq_attachment_execution_timeline_sequence UNIQUE (execution_id, attached_sequence);


--
-- Name: execution_revisions uq_execution_revision_number; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT uq_execution_revision_number UNIQUE (execution_id, revision_number);


--
-- Name: execution_revisions uq_execution_revision_timeline_sequence; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT uq_execution_revision_timeline_sequence UNIQUE (execution_id, timeline_sequence);


--
-- Name: statuses uq_statuses_status_set_name; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.statuses
    ADD CONSTRAINT uq_statuses_status_set_name UNIQUE (status_set_id, name);


--
-- Name: user_groups user_groups_name_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.user_groups
    ADD CONSTRAINT user_groups_name_key UNIQUE (name);


--
-- Name: user_groups user_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.user_groups
    ADD CONSTRAINT user_groups_pkey PRIMARY KEY (id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: attachment_edited_at_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX attachment_edited_at_idx ON public.attachments USING btree (edited_at);


--
-- Name: attachment_edited_by_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX attachment_edited_by_idx ON public.attachments USING btree (edited_by);


--
-- Name: attachment_execution_timeline_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX attachment_execution_timeline_idx ON public.attachments USING btree (execution_id, attached_sequence);


--
-- Name: attachment_original_filename_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX attachment_original_filename_idx ON public.attachments USING btree (original_filename);


--
-- Name: attachment_uploaded_at_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX attachment_uploaded_at_idx ON public.attachments USING btree (uploaded_at);


--
-- Name: attachment_uploaded_by_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX attachment_uploaded_by_idx ON public.attachments USING btree (uploaded_by);


--
-- Name: category_test_suite_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX category_test_suite_idx ON public.categories USING btree (test_suite_id);


--
-- Name: execution_relationship_execution_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX execution_relationship_execution_idx ON public.execution_relationships USING btree (execution_id);


--
-- Name: execution_relationship_related_execution_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX execution_relationship_related_execution_idx ON public.execution_relationships USING btree (related_execution_id);


--
-- Name: execution_relationship_relation_type_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX execution_relationship_relation_type_idx ON public.execution_relationships USING btree (relation_type_id);


--
-- Name: execution_revision_execution_created_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX execution_revision_execution_created_idx ON public.execution_revisions USING btree (execution_id, created_at);


--
-- Name: execution_revision_execution_timeline_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX execution_revision_execution_timeline_idx ON public.execution_revisions USING btree (execution_id, timeline_sequence);


--
-- Name: execution_run_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX execution_run_idx ON public.executions USING btree (run_id);


--
-- Name: execution_test_case_version_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX execution_test_case_version_idx ON public.executions USING btree (test_case_version_id);


--
-- Name: group_member_group_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX group_member_group_idx ON public.groups_members USING btree (group_id);


--
-- Name: group_member_user_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX group_member_user_idx ON public.groups_members USING btree (user_id);


--
-- Name: group_permissions_group_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX group_permissions_group_idx ON public.group_permissions USING btree (group_id);


--
-- Name: group_permissions_permission_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX group_permissions_permission_idx ON public.group_permissions USING btree (permission_id);


--
-- Name: project_member_project_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX project_member_project_idx ON public.project_members USING btree (project_id);


--
-- Name: project_member_role_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX project_member_role_idx ON public.project_members USING btree (role_id);


--
-- Name: project_member_user_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX project_member_user_idx ON public.project_members USING btree (user_id);


--
-- Name: project_name_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX project_name_idx ON public.projects USING btree (name);


--
-- Name: project_role_permissions_permission_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX project_role_permissions_permission_idx ON public.project_role_permissions USING btree (permission_id);


--
-- Name: project_role_permissions_role_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX project_role_permissions_role_idx ON public.project_role_permissions USING btree (role_id);


--
-- Name: request_events_occurred_at_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX request_events_occurred_at_idx ON public.request_events USING btree (occurred_at);


--
-- Name: request_events_session_id_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX request_events_session_id_idx ON public.request_events USING btree (session_id);


--
-- Name: run_name_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX run_name_idx ON public.runs USING btree (name);


--
-- Name: run_project_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX run_project_idx ON public.runs USING btree (project_id);


--
-- Name: session_token_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX session_token_idx ON public.sessions USING btree (token);


--
-- Name: session_user_id_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX session_user_id_idx ON public.sessions USING btree (user_id);


--
-- Name: test_case_category_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_case_category_idx ON public.test_cases USING btree (category_id);


--
-- Name: test_case_version_copied_from_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_case_version_copied_from_idx ON public.test_case_versions USING btree (copied_from_version_id);


--
-- Name: test_case_version_created_at_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_case_version_created_at_idx ON public.test_case_versions USING btree (created_at);


--
-- Name: test_case_version_created_by_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_case_version_created_by_idx ON public.test_case_versions USING btree (created_by);


--
-- Name: test_case_version_environment_shape_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_case_version_environment_shape_idx ON public.test_case_versions USING btree (environment_shape_id);


--
-- Name: test_case_version_parent_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE UNIQUE INDEX test_case_version_parent_idx ON public.test_case_versions USING btree (parent_version_id) WHERE (parent_version_id IS NOT NULL);


--
-- Name: test_case_version_single_root_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE UNIQUE INDEX test_case_version_single_root_idx ON public.test_case_versions USING btree (test_case_id) WHERE (parent_version_id IS NULL);


--
-- Name: test_case_version_status_set_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_case_version_status_set_idx ON public.test_case_versions USING btree (status_set_id);


--
-- Name: test_case_version_test_case_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_case_version_test_case_idx ON public.test_case_versions USING btree (test_case_id);


--
-- Name: test_suite_project_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX test_suite_project_idx ON public.test_suites USING btree (project_id);


--
-- Name: user_group_created_by_idx; Type: INDEX; Schema: public; Owner: testarray
--

CREATE INDEX user_group_created_by_idx ON public.user_groups USING btree (created_by_id);


--
-- Name: attachments attachments_edited_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_edited_by_fkey FOREIGN KEY (edited_by) REFERENCES public.users(id);


--
-- Name: attachments attachments_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id);


--
-- Name: attachments attachments_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id);


--
-- Name: categories categories_test_suite_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_test_suite_id_fkey FOREIGN KEY (test_suite_id) REFERENCES public.test_suites(id);


--
-- Name: execution_relationships execution_relationships_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationships
    ADD CONSTRAINT execution_relationships_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id);


--
-- Name: execution_relationships execution_relationships_related_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationships
    ADD CONSTRAINT execution_relationships_related_execution_id_fkey FOREIGN KEY (related_execution_id) REFERENCES public.executions(id);


--
-- Name: execution_relationships execution_relationships_relation_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_relationships
    ADD CONSTRAINT execution_relationships_relation_type_id_fkey FOREIGN KEY (relation_type_id) REFERENCES public.execution_relationship_types(id);


--
-- Name: execution_revisions execution_revisions_assigned_to_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT execution_revisions_assigned_to_fkey FOREIGN KEY (assigned_to) REFERENCES public.users(id);


--
-- Name: execution_revisions execution_revisions_completed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT execution_revisions_completed_by_fkey FOREIGN KEY (completed_by) REFERENCES public.users(id);


--
-- Name: execution_revisions execution_revisions_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT execution_revisions_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: execution_revisions execution_revisions_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT execution_revisions_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.executions(id);


--
-- Name: execution_revisions execution_revisions_started_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT execution_revisions_started_by_fkey FOREIGN KEY (started_by) REFERENCES public.users(id);


--
-- Name: execution_revisions execution_revisions_status_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.execution_revisions
    ADD CONSTRAINT execution_revisions_status_id_fkey FOREIGN KEY (status_id) REFERENCES public.statuses(id);


--
-- Name: executions executions_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.executions
    ADD CONSTRAINT executions_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: executions executions_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.executions
    ADD CONSTRAINT executions_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.runs(id);


--
-- Name: executions executions_test_case_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.executions
    ADD CONSTRAINT executions_test_case_version_id_fkey FOREIGN KEY (test_case_version_id) REFERENCES public.test_case_versions(id);


--
-- Name: group_permissions group_permissions_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.group_permissions
    ADD CONSTRAINT group_permissions_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.user_groups(id);


--
-- Name: group_permissions group_permissions_permission_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.group_permissions
    ADD CONSTRAINT group_permissions_permission_id_fkey FOREIGN KEY (permission_id) REFERENCES public.platform_permissions(id);


--
-- Name: groups_members groups_members_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.groups_members
    ADD CONSTRAINT groups_members_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.user_groups(id);


--
-- Name: groups_members groups_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.groups_members
    ADD CONSTRAINT groups_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: project_members project_members_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: project_members project_members_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.project_roles(id);


--
-- Name: project_members project_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT project_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: project_role_permissions project_role_permissions_permission_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_role_permissions
    ADD CONSTRAINT project_role_permissions_permission_id_fkey FOREIGN KEY (permission_id) REFERENCES public.project_permissions(id);


--
-- Name: project_role_permissions project_role_permissions_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.project_role_permissions
    ADD CONSTRAINT project_role_permissions_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.project_roles(id);


--
-- Name: projects projects_client_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_client_id_fkey FOREIGN KEY (client_id) REFERENCES public.clients(id);


--
-- Name: projects projects_creator_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT projects_creator_id_fkey FOREIGN KEY (creator_id) REFERENCES public.users(id);


--
-- Name: runs runs_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.runs
    ADD CONSTRAINT runs_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: runs runs_done_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.runs
    ADD CONSTRAINT runs_done_by_fkey FOREIGN KEY (done_by) REFERENCES public.users(id);


--
-- Name: runs runs_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.runs
    ADD CONSTRAINT runs_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: runs runs_started_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.runs
    ADD CONSTRAINT runs_started_by_fkey FOREIGN KEY (started_by) REFERENCES public.users(id);


--
-- Name: sessions sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: statuses statuses_status_set_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.statuses
    ADD CONSTRAINT statuses_status_set_id_fkey FOREIGN KEY (status_set_id) REFERENCES public.status_sets(id);


--
-- Name: test_case_versions test_case_versions_copied_from_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_versions_copied_from_version_id_fkey FOREIGN KEY (copied_from_version_id) REFERENCES public.test_case_versions(id);


--
-- Name: test_case_versions test_case_versions_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_versions_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: test_case_versions test_case_versions_environment_shape_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_versions_environment_shape_id_fkey FOREIGN KEY (environment_shape_id) REFERENCES public.environment_shapes(id);


--
-- Name: test_case_versions test_case_versions_parent_case_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_versions_parent_case_fkey FOREIGN KEY (test_case_id, parent_version_id) REFERENCES public.test_case_versions(test_case_id, id);


--
-- Name: test_case_versions test_case_versions_status_set_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_versions_status_set_id_fkey FOREIGN KEY (status_set_id) REFERENCES public.status_sets(id);


--
-- Name: test_case_versions test_case_versions_test_case_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_case_versions
    ADD CONSTRAINT test_case_versions_test_case_id_fkey FOREIGN KEY (test_case_id) REFERENCES public.test_cases(id);


--
-- Name: test_cases test_cases_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_cases
    ADD CONSTRAINT test_cases_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.categories(id);


--
-- Name: test_suites test_suites_creator_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_suites
    ADD CONSTRAINT test_suites_creator_id_fkey FOREIGN KEY (creator_id) REFERENCES public.users(id);


--
-- Name: test_suites test_suites_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.test_suites
    ADD CONSTRAINT test_suites_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.projects(id);


--
-- Name: user_groups user_groups_created_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testarray
--

ALTER TABLE ONLY public.user_groups
    ADD CONSTRAINT user_groups_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id);


--
-- PostgreSQL database dump complete
--

\unrestrict wOvTDP4P2i7ltPx5HhJRtOIt4IJdW5wOFU7WYCjSo1RobNJR9r437MshMtBasC6

