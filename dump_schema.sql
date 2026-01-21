--
-- PostgreSQL database dump
--

\restrict begpOfidngw5mco6WdYO1t7uwrcHEQMP2cMw5EoFwZGDa4i2FyhC2qAzrsQUxip

-- Dumped from database version 18.0
-- Dumped by pg_dump version 18.0

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS '';


--
-- Name: emailcategory; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.emailcategory AS ENUM (
    'freight_quote',
    'customs_inquiry',
    'clearance_request',
    'documentation',
    'query',
    'spam',
    'other'
);


--
-- Name: emailstatus; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.emailstatus AS ENUM (
    'UNPROCESSED',
    'PROCESSING',
    'COMPLETED',
    'FAILED',
    'ignored',
    'IGNORED'
);


--
-- Name: jobstatus; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.jobstatus AS ENUM (
    'draft',
    'documentation_pending',
    'submitted',
    'in_transit',
    'customs_processing',
    'customs_hold',
    'cleared',
    'released',
    'delivered',
    'cancelled'
);


--
-- Name: shipmentstatus; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.shipmentstatus AS ENUM (
    'INCOMPLETE',
    'PENDING_INFO',
    'COMPLETE',
    'CREATED'
);


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: agent_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_logs (
    id integer NOT NULL,
    email_id integer,
    agent_step character varying(100),
    input_data json,
    output_data json,
    decision text,
    created_at timestamp without time zone,
    execution_time integer
);


--
-- Name: agent_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.agent_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agent_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.agent_logs_id_seq OWNED BY public.agent_logs.id;


--
-- Name: ai_usage_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_usage_logs (
    id integer NOT NULL,
    operation_type character varying(100) NOT NULL,
    model character varying(50) NOT NULL,
    input_tokens integer DEFAULT 0 NOT NULL,
    output_tokens integer DEFAULT 0 NOT NULL,
    total_tokens integer DEFAULT 0 NOT NULL,
    cost numeric(10,6) DEFAULT 0.0 NOT NULL,
    email_id integer,
    session_id integer,
    extra_metadata jsonb,
    "timestamp" timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: ai_usage_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ai_usage_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ai_usage_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ai_usage_logs_id_seq OWNED BY public.ai_usage_logs.id;


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: clearance_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.clearance_jobs (
    id integer CONSTRAINT shipment_sessions_id_not_null NOT NULL,
    email_id integer CONSTRAINT shipment_sessions_email_id_not_null NOT NULL,
    vendor_id integer,
    sender_name character varying(255),
    sender_address text,
    sender_city character varying(100),
    sender_state character varying(100),
    sender_zipcode character varying(20),
    sender_country character varying(100),
    sender_phone character varying(50),
    recipient_name character varying(255),
    recipient_address text,
    recipient_city character varying(100),
    recipient_state character varying(100),
    recipient_zipcode character varying(20),
    recipient_country character varying(100),
    recipient_phone character varying(50),
    package_weight character varying(50),
    package_dimensions character varying(100),
    package_description text,
    package_value character varying(50),
    service_type character varying(100),
    pickup_date timestamp without time zone,
    delivery_date timestamp without time zone,
    status public.jobstatus,
    missing_fields json,
    extracted_data json,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    completed_at timestamp without time zone,
    vendor_notified_at timestamp without time zone,
    vendor_replied_at timestamp without time zone,
    vendor_reply_message_id character varying(255),
    vendor_reply_content text,
    missing_info_updated_at timestamp without time zone,
    thread_id character varying(255),
    subject text,
    hs_code character varying(100),
    tracking_number character varying(100),
    booking_number character varying(100),
    reference_number character varying(100),
    bill_of_lading character varying(100),
    transport_mode character varying(50),
    incoterm character varying(20),
    shipment_date timestamp without time zone,
    estimated_arrival_date timestamp without time zone,
    cargo_description text,
    cargo_weight character varying(50),
    cargo_dimensions character varying(100),
    cargo_value character varying(50),
    customs_status character varying(50),
    duties_paid boolean DEFAULT false,
    bond_required boolean DEFAULT false,
    required_documents json
);


--
-- Name: custom_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.custom_categories (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    description text NOT NULL,
    keywords json,
    color character varying(20) DEFAULT '#6366f1'::character varying,
    active boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: custom_categories_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.custom_categories_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: custom_categories_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.custom_categories_id_seq OWNED BY public.custom_categories.id;


--
-- Name: email_responses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.email_responses (
    id integer NOT NULL,
    email_id integer NOT NULL,
    response_message_id character varying(255),
    subject text,
    body text,
    response_type character varying(50),
    missing_fields_requested json,
    sent_at timestamp without time zone,
    created_at timestamp without time zone,
    attachment_count integer DEFAULT 0,
    attachment_info json
);


--
-- Name: email_responses_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.email_responses_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: email_responses_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.email_responses_id_seq OWNED BY public.email_responses.id;


--
-- Name: emails; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.emails (
    id integer NOT NULL,
    message_id character varying(255) NOT NULL,
    thread_id character varying(255),
    sender_email character varying(255) NOT NULL,
    sender_name character varying(255),
    subject text,
    body text,
    category public.emailcategory,
    is_shipping_request boolean,
    status public.emailstatus,
    processed_at timestamp without time zone,
    error_message text,
    received_at timestamp without time zone NOT NULL,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    is_forwarded boolean DEFAULT false,
    is_reply boolean DEFAULT false,
    body_html text,
    custom_category character varying(100),
    attachment_count integer DEFAULT 0,
    attachment_info json,
    is_freight_request boolean DEFAULT false NOT NULL
);


--
-- Name: emails_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.emails_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: emails_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.emails_id_seq OWNED BY public.emails.id;


--
-- Name: shipment_sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.shipment_sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: shipment_sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.shipment_sessions_id_seq OWNED BY public.clearance_jobs.id;


--
-- Name: system_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.system_config (
    id integer NOT NULL,
    key character varying(50) NOT NULL,
    value json NOT NULL,
    updated_at timestamp without time zone
);


--
-- Name: system_config_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.system_config_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: system_config_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.system_config_id_seq OWNED BY public.system_config.id;


--
-- Name: vendors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vendors (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    email character varying(255) NOT NULL,
    phone character varying(50),
    company character varying(255),
    address text,
    vendor_type character varying(50),
    rating integer,
    description text,
    active boolean,
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


--
-- Name: vendors_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.vendors_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vendors_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.vendors_id_seq OWNED BY public.vendors.id;


--
-- Name: agent_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_logs ALTER COLUMN id SET DEFAULT nextval('public.agent_logs_id_seq'::regclass);


--
-- Name: ai_usage_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage_logs ALTER COLUMN id SET DEFAULT nextval('public.ai_usage_logs_id_seq'::regclass);


--
-- Name: clearance_jobs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.clearance_jobs ALTER COLUMN id SET DEFAULT nextval('public.shipment_sessions_id_seq'::regclass);


--
-- Name: custom_categories id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_categories ALTER COLUMN id SET DEFAULT nextval('public.custom_categories_id_seq'::regclass);


--
-- Name: email_responses id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.email_responses ALTER COLUMN id SET DEFAULT nextval('public.email_responses_id_seq'::regclass);


--
-- Name: emails id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.emails ALTER COLUMN id SET DEFAULT nextval('public.emails_id_seq'::regclass);


--
-- Name: system_config id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_config ALTER COLUMN id SET DEFAULT nextval('public.system_config_id_seq'::regclass);


--
-- Name: vendors id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vendors ALTER COLUMN id SET DEFAULT nextval('public.vendors_id_seq'::regclass);


--
-- Name: agent_logs agent_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_logs
    ADD CONSTRAINT agent_logs_pkey PRIMARY KEY (id);


--
-- Name: ai_usage_logs ai_usage_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage_logs
    ADD CONSTRAINT ai_usage_logs_pkey PRIMARY KEY (id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: custom_categories custom_categories_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_categories
    ADD CONSTRAINT custom_categories_name_key UNIQUE (name);


--
-- Name: custom_categories custom_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_categories
    ADD CONSTRAINT custom_categories_pkey PRIMARY KEY (id);


--
-- Name: email_responses email_responses_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.email_responses
    ADD CONSTRAINT email_responses_pkey PRIMARY KEY (id);


--
-- Name: email_responses email_responses_response_message_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.email_responses
    ADD CONSTRAINT email_responses_response_message_id_key UNIQUE (response_message_id);


--
-- Name: emails emails_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.emails
    ADD CONSTRAINT emails_pkey PRIMARY KEY (id);


--
-- Name: clearance_jobs shipment_sessions_email_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.clearance_jobs
    ADD CONSTRAINT shipment_sessions_email_id_key UNIQUE (email_id);


--
-- Name: clearance_jobs shipment_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.clearance_jobs
    ADD CONSTRAINT shipment_sessions_pkey PRIMARY KEY (id);


--
-- Name: system_config system_config_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_config
    ADD CONSTRAINT system_config_pkey PRIMARY KEY (id);


--
-- Name: vendors vendors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vendors
    ADD CONSTRAINT vendors_pkey PRIMARY KEY (id);


--
-- Name: idx_ai_usage_logs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ai_usage_logs_created_at ON public.ai_usage_logs USING btree ("timestamp");


--
-- Name: idx_ai_usage_logs_email_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ai_usage_logs_email_id ON public.ai_usage_logs USING btree (email_id);


--
-- Name: idx_ai_usage_logs_model; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ai_usage_logs_model ON public.ai_usage_logs USING btree (model);


--
-- Name: idx_ai_usage_logs_operation_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ai_usage_logs_operation_type ON public.ai_usage_logs USING btree (operation_type);


--
-- Name: idx_ai_usage_logs_session_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ai_usage_logs_session_id ON public.ai_usage_logs USING btree (session_id);


--
-- Name: idx_custom_categories_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_custom_categories_active ON public.custom_categories USING btree (active);


--
-- Name: idx_custom_categories_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_custom_categories_name ON public.custom_categories USING btree (name);


--
-- Name: idx_shipment_sessions_bill_of_lading; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_shipment_sessions_bill_of_lading ON public.clearance_jobs USING btree (bill_of_lading);


--
-- Name: idx_shipment_sessions_booking_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_shipment_sessions_booking_number ON public.clearance_jobs USING btree (booking_number);


--
-- Name: idx_shipment_sessions_hs_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_shipment_sessions_hs_code ON public.clearance_jobs USING btree (hs_code);


--
-- Name: idx_shipment_sessions_reference_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_shipment_sessions_reference_number ON public.clearance_jobs USING btree (reference_number);


--
-- Name: idx_shipment_sessions_tracking_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_shipment_sessions_tracking_number ON public.clearance_jobs USING btree (tracking_number);


--
-- Name: ix_agent_logs_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_logs_id ON public.agent_logs USING btree (id);


--
-- Name: ix_clearance_jobs_customs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_clearance_jobs_customs_status ON public.clearance_jobs USING btree (customs_status);


--
-- Name: ix_clearance_jobs_transport_mode; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_clearance_jobs_transport_mode ON public.clearance_jobs USING btree (transport_mode);


--
-- Name: ix_email_responses_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_email_responses_id ON public.email_responses USING btree (id);


--
-- Name: ix_emails_custom_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_emails_custom_category ON public.emails USING btree (custom_category);


--
-- Name: ix_emails_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_emails_id ON public.emails USING btree (id);


--
-- Name: ix_emails_message_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_emails_message_id ON public.emails USING btree (message_id);


--
-- Name: ix_emails_sender_email; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_emails_sender_email ON public.emails USING btree (sender_email);


--
-- Name: ix_emails_thread_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_emails_thread_id ON public.emails USING btree (thread_id);


--
-- Name: ix_shipment_sessions_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_shipment_sessions_id ON public.clearance_jobs USING btree (id);


--
-- Name: ix_system_config_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_system_config_id ON public.system_config USING btree (id);


--
-- Name: ix_system_config_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_system_config_key ON public.system_config USING btree (key);


--
-- Name: ix_vendors_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_vendors_active ON public.vendors USING btree (active);


--
-- Name: ix_vendors_company; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_vendors_company ON public.vendors USING btree (company);


--
-- Name: ix_vendors_email; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_vendors_email ON public.vendors USING btree (email);


--
-- Name: ix_vendors_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_vendors_id ON public.vendors USING btree (id);


--
-- Name: ix_vendors_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_vendors_name ON public.vendors USING btree (name);


--
-- Name: ix_vendors_vendor_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_vendors_vendor_type ON public.vendors USING btree (vendor_type);


--
-- Name: agent_logs agent_logs_email_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_logs
    ADD CONSTRAINT agent_logs_email_id_fkey FOREIGN KEY (email_id) REFERENCES public.emails(id);


--
-- Name: ai_usage_logs ai_usage_logs_email_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage_logs
    ADD CONSTRAINT ai_usage_logs_email_id_fkey FOREIGN KEY (email_id) REFERENCES public.emails(id) ON DELETE SET NULL;


--
-- Name: ai_usage_logs ai_usage_logs_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage_logs
    ADD CONSTRAINT ai_usage_logs_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.clearance_jobs(id) ON DELETE SET NULL;


--
-- Name: email_responses email_responses_email_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.email_responses
    ADD CONSTRAINT email_responses_email_id_fkey FOREIGN KEY (email_id) REFERENCES public.emails(id);


--
-- Name: clearance_jobs shipment_sessions_email_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.clearance_jobs
    ADD CONSTRAINT shipment_sessions_email_id_fkey FOREIGN KEY (email_id) REFERENCES public.emails(id);


--
-- Name: clearance_jobs shipment_sessions_vendor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.clearance_jobs
    ADD CONSTRAINT shipment_sessions_vendor_id_fkey FOREIGN KEY (vendor_id) REFERENCES public.vendors(id);


--
-- PostgreSQL database dump complete
--

\unrestrict begpOfidngw5mco6WdYO1t7uwrcHEQMP2cMw5EoFwZGDa4i2FyhC2qAzrsQUxip

