"""Immutable initial schema for Native Hunter.

This revision is a frozen SQL snapshot. Do not import current ORM models here:
future model changes belong in new Alembic revisions.
"""
from alembic import op

revision = "d9020c5dc68c"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = "native_hunter"


def upgrade() -> None:
    # The schema itself is bootstrapped by alembic/env.py. All objects below
    # are explicitly schema-qualified and independent of current ORM metadata.
    op.execute("""
        CREATE TABLE native_hunter.publishers (
            id UUID NOT NULL,
            name VARCHAR(200) NOT NULL,
            domain VARCHAR(255) NOT NULL,
            country_code VARCHAR(2) DEFAULT 'AR' NOT NULL,
            category VARCHAR(120),
            monitoring_status VARCHAR(30) DEFAULT 'active' NOT NULL,
            priority INTEGER DEFAULT '2' NOT NULL,
            notes TEXT,
            metadata JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_publishers PRIMARY KEY (id),
            CONSTRAINT uq_publishers_domain UNIQUE (domain)
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.ad_networks (
            id UUID NOT NULL,
            name VARCHAR(100) NOT NULL,
            website TEXT,
            status VARCHAR(30) DEFAULT 'active' NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ad_networks PRIMARY KEY (id),
            CONSTRAINT uq_ad_networks_name UNIQUE (name)
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.advertisers (
            id UUID NOT NULL,
            name VARCHAR(200),
            website TEXT,
            country_code VARCHAR(2),
            identification_confidence NUMERIC(4, 3),
            identification_source VARCHAR(120),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_advertisers PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.assets (
            id UUID NOT NULL,
            asset_type VARCHAR(40) NOT NULL,
            storage_provider VARCHAR(40),
            storage_key TEXT,
            public_url TEXT,
            mime_type VARCHAR(120),
            file_size_bytes INTEGER,
            sha256 VARCHAR(64) NOT NULL,
            width INTEGER,
            height INTEGER,
            captured_at TIMESTAMP WITH TIME ZONE,
            metadata JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_assets PRIMARY KEY (id),
            CONSTRAINT uq_assets_sha256 UNIQUE (sha256),
            CONSTRAINT ck_assets_file_size_nonnegative CHECK (file_size_bytes IS NULL OR file_size_bytes >= 0)
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.offers (
            id UUID NOT NULL,
            advertiser_id UUID,
            name VARCHAR(250),
            vertical VARCHAR(120),
            subvertical VARCHAR(120),
            product_type VARCHAR(120),
            country_code VARCHAR(2),
            funnel_type VARCHAR(100),
            angle TEXT,
            promise TEXT,
            primary_domain VARCHAR(255),
            status VARCHAR(30) DEFAULT 'unverified' NOT NULL,
            classification_confidence NUMERIC(4, 3),
            classification_source VARCHAR(120),
            metadata JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_offers PRIMARY KEY (id),
            CONSTRAINT fk_offers_advertiser_id_advertisers FOREIGN KEY (advertiser_id)
                REFERENCES native_hunter.advertisers (id) ON DELETE SET NULL
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.publisher_pages (
            id UUID NOT NULL,
            publisher_id UUID NOT NULL,
            url TEXT NOT NULL,
            normalized_url TEXT NOT NULL,
            page_type VARCHAR(60),
            category VARCHAR(120),
            status VARCHAR(30) DEFAULT 'pending' NOT NULL,
            crawl_frequency_minutes INTEGER DEFAULT '1440' NOT NULL,
            priority INTEGER DEFAULT '2' NOT NULL,
            last_visited_at TIMESTAMP WITH TIME ZONE,
            next_visit_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_publisher_pages PRIMARY KEY (id),
            CONSTRAINT uq_publisher_pages_normalized_url UNIQUE (normalized_url),
            CONSTRAINT fk_publisher_pages_publisher_id_publishers FOREIGN KEY (publisher_id)
                REFERENCES native_hunter.publishers (id) ON DELETE RESTRICT
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.landing_pages (
            id UUID NOT NULL,
            offer_id UUID,
            original_url TEXT NOT NULL,
            final_url TEXT,
            normalized_final_url TEXT,
            domain VARCHAR(255),
            http_status INTEGER,
            content_type VARCHAR(120),
            first_captured_at TIMESTAMP WITH TIME ZONE,
            last_captured_at TIMESTAMP WITH TIME ZONE,
            latest_content_hash VARCHAR(64),
            latest_text_asset_id UUID,
            inspection_status VARCHAR(30) DEFAULT 'pending' NOT NULL,
            metadata JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_landing_pages PRIMARY KEY (id),
            CONSTRAINT fk_landing_pages_offer_id_offers FOREIGN KEY (offer_id)
                REFERENCES native_hunter.offers (id) ON DELETE SET NULL,
            CONSTRAINT fk_landing_pages_latest_text_asset_id_assets FOREIGN KEY (latest_text_asset_id)
                REFERENCES native_hunter.assets (id) ON DELETE SET NULL
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.ads (
            id UUID NOT NULL,
            advertiser_id UUID,
            offer_id UUID,
            network_id UUID,
            external_id VARCHAR(255),
            status VARCHAR(30) DEFAULT 'active' NOT NULL,
            first_seen_at TIMESTAMP WITH TIME ZONE,
            last_seen_at TIMESTAMP WITH TIME ZONE,
            metadata JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ads PRIMARY KEY (id),
            CONSTRAINT fk_ads_advertiser_id_advertisers FOREIGN KEY (advertiser_id)
                REFERENCES native_hunter.advertisers (id) ON DELETE SET NULL,
            CONSTRAINT fk_ads_offer_id_offers FOREIGN KEY (offer_id)
                REFERENCES native_hunter.offers (id) ON DELETE SET NULL,
            CONSTRAINT fk_ads_network_id_ad_networks FOREIGN KEY (network_id)
                REFERENCES native_hunter.ad_networks (id) ON DELETE SET NULL
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.ad_creatives (
            id UUID NOT NULL,
            fingerprint VARCHAR(64) NOT NULL,
            title TEXT,
            description TEXT,
            call_to_action VARCHAR(200),
            image_asset_id UUID,
            format VARCHAR(40),
            language VARCHAR(12),
            device_hint VARCHAR(30),
            first_seen_at TIMESTAMP WITH TIME ZONE,
            last_seen_at TIMESTAMP WITH TIME ZONE,
            raw_payload JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ad_creatives PRIMARY KEY (id),
            CONSTRAINT uq_ad_creatives_fingerprint UNIQUE (fingerprint),
            CONSTRAINT fk_ad_creatives_image_asset_id_assets FOREIGN KEY (image_asset_id)
                REFERENCES native_hunter.assets (id) ON DELETE SET NULL
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.capture_jobs (
            id UUID NOT NULL,
            publisher_page_id UUID NOT NULL,
            job_type VARCHAR(40) NOT NULL,
            priority INTEGER DEFAULT '2' NOT NULL,
            status VARCHAR(30) DEFAULT 'queued' NOT NULL,
            scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL,
            attempts INTEGER DEFAULT '0' NOT NULL,
            max_attempts INTEGER DEFAULT '3' NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_capture_jobs PRIMARY KEY (id),
            CONSTRAINT fk_capture_jobs_publisher_page_id_publisher_pages FOREIGN KEY (publisher_page_id)
                REFERENCES native_hunter.publisher_pages (id) ON DELETE RESTRICT
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.capture_runs (
            id UUID NOT NULL,
            capture_job_id UUID,
            publisher_page_id UUID,
            landing_page_id UUID,
            status VARCHAR(30) NOT NULL,
            started_at TIMESTAMP WITH TIME ZONE NOT NULL,
            finished_at TIMESTAMP WITH TIME ZONE,
            worker_name VARCHAR(120),
            error_code VARCHAR(80),
            error_message TEXT,
            pages_checked INTEGER DEFAULT '0' NOT NULL,
            ads_detected INTEGER DEFAULT '0' NOT NULL,
            result_metadata JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_capture_runs PRIMARY KEY (id),
            CONSTRAINT fk_capture_runs_capture_job_id_capture_jobs FOREIGN KEY (capture_job_id)
                REFERENCES native_hunter.capture_jobs (id) ON DELETE SET NULL,
            CONSTRAINT fk_capture_runs_publisher_page_id_publisher_pages FOREIGN KEY (publisher_page_id)
                REFERENCES native_hunter.publisher_pages (id) ON DELETE SET NULL,
            CONSTRAINT fk_capture_runs_landing_page_id_landing_pages FOREIGN KEY (landing_page_id)
                REFERENCES native_hunter.landing_pages (id) ON DELETE SET NULL
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.ad_creative_assignments (
            ad_id UUID NOT NULL,
            creative_id UUID NOT NULL,
            first_seen_at TIMESTAMP WITH TIME ZONE,
            last_seen_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ad_creative_assignments PRIMARY KEY (ad_id, creative_id),
            CONSTRAINT fk_ad_creative_assignments_ad_id_ads FOREIGN KEY (ad_id)
                REFERENCES native_hunter.ads (id) ON DELETE RESTRICT,
            CONSTRAINT fk_ad_creative_assignments_creative_id_ad_creatives FOREIGN KEY (creative_id)
                REFERENCES native_hunter.ad_creatives (id) ON DELETE RESTRICT
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.ad_observations (
            id UUID NOT NULL,
            ad_id UUID NOT NULL,
            creative_id UUID NOT NULL,
            publisher_id UUID NOT NULL,
            publisher_page_id UUID,
            network_id UUID,
            source_url TEXT NOT NULL,
            observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
            device_type VARCHAR(30),
            viewport_width INTEGER,
            viewport_height INTEGER,
            placement_label VARCHAR(200),
            position_hint VARCHAR(120),
            landing_page_id UUID,
            capture_run_id UUID,
            evidence_asset_id UUID,
            detection_method VARCHAR(80),
            detection_confidence NUMERIC(4, 3),
            raw_metadata JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_ad_observations PRIMARY KEY (id),
            CONSTRAINT fk_ad_observations_ad_id_ads FOREIGN KEY (ad_id)
                REFERENCES native_hunter.ads (id) ON DELETE RESTRICT,
            CONSTRAINT fk_ad_observations_creative_id_ad_creatives FOREIGN KEY (creative_id)
                REFERENCES native_hunter.ad_creatives (id) ON DELETE RESTRICT,
            CONSTRAINT fk_ad_observations_publisher_id_publishers FOREIGN KEY (publisher_id)
                REFERENCES native_hunter.publishers (id) ON DELETE RESTRICT,
            CONSTRAINT fk_ad_observations_publisher_page_id_publisher_pages FOREIGN KEY (publisher_page_id)
                REFERENCES native_hunter.publisher_pages (id) ON DELETE SET NULL,
            CONSTRAINT fk_ad_observations_network_id_ad_networks FOREIGN KEY (network_id)
                REFERENCES native_hunter.ad_networks (id) ON DELETE SET NULL,
            CONSTRAINT fk_ad_observations_landing_page_id_landing_pages FOREIGN KEY (landing_page_id)
                REFERENCES native_hunter.landing_pages (id) ON DELETE SET NULL,
            CONSTRAINT fk_ad_observations_capture_run_id_capture_runs FOREIGN KEY (capture_run_id)
                REFERENCES native_hunter.capture_runs (id) ON DELETE SET NULL,
            CONSTRAINT fk_ad_observations_evidence_asset_id_assets FOREIGN KEY (evidence_asset_id)
                REFERENCES native_hunter.assets (id) ON DELETE SET NULL
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.redirect_events (
            id UUID NOT NULL,
            landing_page_id UUID NOT NULL,
            capture_run_id UUID NOT NULL,
            sequence_number INTEGER NOT NULL,
            source_url TEXT NOT NULL,
            destination_url TEXT NOT NULL,
            http_status INTEGER,
            observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
            CONSTRAINT pk_redirect_events PRIMARY KEY (id),
            CONSTRAINT uq_redirect_events_run_sequence UNIQUE (capture_run_id, sequence_number),
            CONSTRAINT fk_redirect_events_landing_page_id_landing_pages FOREIGN KEY (landing_page_id)
                REFERENCES native_hunter.landing_pages (id) ON DELETE RESTRICT,
            CONSTRAINT fk_redirect_events_capture_run_id_capture_runs FOREIGN KEY (capture_run_id)
                REFERENCES native_hunter.capture_runs (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE TABLE native_hunter.agent_logs (
            id UUID NOT NULL,
            capture_run_id UUID,
            agent_name VARCHAR(120) NOT NULL,
            level VARCHAR(20) NOT NULL,
            event_type VARCHAR(100) NOT NULL,
            message TEXT NOT NULL,
            context JSONB NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_agent_logs PRIMARY KEY (id),
            CONSTRAINT fk_agent_logs_capture_run_id_capture_runs FOREIGN KEY (capture_run_id)
                REFERENCES native_hunter.capture_runs (id) ON DELETE SET NULL
        )
    """)

    # Explicit indexes preserve the indexes declared by the original ORM schema.
    indexes = [
        ("ix_native_hunter_offers_advertiser_id", "offers", "advertiser_id"),
        ("ix_native_hunter_offers_vertical", "offers", "vertical"),
        ("ix_native_hunter_offers_primary_domain", "offers", "primary_domain"),
        ("ix_native_hunter_publisher_pages_publisher_id", "publisher_pages", "publisher_id"),
        ("ix_native_hunter_landing_pages_offer_id", "landing_pages", "offer_id"),
        ("ix_native_hunter_landing_pages_domain", "landing_pages", "domain"),
        ("ix_native_hunter_landing_pages_latest_content_hash", "landing_pages", "latest_content_hash"),
        ("ix_native_hunter_landing_pages_normalized_final_url", "landing_pages", "normalized_final_url"),
        ("ix_native_hunter_ads_advertiser_id", "ads", "advertiser_id"),
        ("ix_native_hunter_ads_offer_id", "ads", "offer_id"),
        ("ix_native_hunter_ads_network_id", "ads", "network_id"),
        ("ix_native_hunter_ads_external_id", "ads", "external_id"),
        ("ix_native_hunter_capture_jobs_publisher_page_id", "capture_jobs", "publisher_page_id"),
        ("ix_native_hunter_capture_jobs_status", "capture_jobs", "status"),
        ("ix_native_hunter_capture_jobs_scheduled_at", "capture_jobs", "scheduled_at"),
        ("ix_native_hunter_capture_runs_capture_job_id", "capture_runs", "capture_job_id"),
        ("ix_native_hunter_capture_runs_publisher_page_id", "capture_runs", "publisher_page_id"),
        ("ix_native_hunter_capture_runs_landing_page_id", "capture_runs", "landing_page_id"),
        ("ix_native_hunter_capture_runs_status", "capture_runs", "status"),
        ("ix_native_hunter_ad_observations_ad_id", "ad_observations", "ad_id"),
        ("ix_native_hunter_ad_observations_creative_id", "ad_observations", "creative_id"),
        ("ix_native_hunter_ad_observations_publisher_id", "ad_observations", "publisher_id"),
        ("ix_native_hunter_ad_observations_observed_at", "ad_observations", "observed_at"),
        ("ix_native_hunter_ad_observations_landing_page_id", "ad_observations", "landing_page_id"),
        ("ix_native_hunter_ad_observations_capture_run_id", "ad_observations", "capture_run_id"),
        ("ix_native_hunter_redirect_events_landing_page_id", "redirect_events", "landing_page_id"),
        ("ix_native_hunter_redirect_events_capture_run_id", "redirect_events", "capture_run_id"),
        ("ix_native_hunter_agent_logs_capture_run_id", "agent_logs", "capture_run_id"),
        ("ix_ad_creative_assignments_creative_id", "ad_creative_assignments", "creative_id"),
    ]
    for index_name, table_name, column_name in indexes:
        op.execute(
            f'CREATE INDEX "{index_name}" ON native_hunter."{table_name}" ("{column_name}")'
        )

    op.execute("""
        CREATE INDEX ix_ad_observations_publisher_observed
        ON native_hunter.ad_observations (publisher_id, observed_at)
    """)
    op.execute("""
        CREATE INDEX ix_ad_observations_creative_observed
        ON native_hunter.ad_observations (creative_id, observed_at)
    """)
    op.execute("""
        CREATE INDEX ix_agent_logs_run_created
        ON native_hunter.agent_logs (capture_run_id, created_at)
    """)


def downgrade() -> None:
    # Reverse dependency order; do not drop the schema or touch public.
    for table_name in (
        "agent_logs",
        "redirect_events",
        "ad_observations",
        "ad_creative_assignments",
        "capture_runs",
        "capture_jobs",
        "ad_creatives",
        "ads",
        "landing_pages",
        "publisher_pages",
        "offers",
        "assets",
        "advertisers",
        "ad_networks",
        "publishers",
    ):
        op.execute(f'DROP TABLE IF EXISTS native_hunter."{table_name}"')
