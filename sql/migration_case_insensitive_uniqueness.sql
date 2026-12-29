-- Replace the former case-sensitive unique constraints with case-insensitive
-- unique indexes. Safe to run against the earlier PostgreSQL schema or the
-- current schema, which may already contain these lower() indexes.
-- No records are inserted, updated, or deleted by this migration.

BEGIN;

-- Prevent concurrent writes between duplicate validation and index creation.
LOCK TABLE
    public.users,
    public.species,
    public.tanks,
    public.batches,
    public.enquiries,
    public.quotations
IN SHARE ROW EXCLUSIVE MODE;

-- Refuse to continue if values collide case-insensitively. Raising an
-- exception aborts this transaction, so none of the DDL below will be applied.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.users
        GROUP BY LOWER(email)
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Case-insensitive duplicate values found in users.email; no schema changes were applied.';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.species
        GROUP BY LOWER(name)
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Case-insensitive duplicate values found in species.name; no schema changes were applied.';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.tanks
        GROUP BY LOWER(code)
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Case-insensitive duplicate values found in tanks.code; no schema changes were applied.';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.batches
        GROUP BY LOWER(batch_code)
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Case-insensitive duplicate values found in batches.batch_code; no schema changes were applied.';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.enquiries
        GROUP BY LOWER(enquiry_code)
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Case-insensitive duplicate values found in enquiries.enquiry_code; no schema changes were applied.';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.quotations
        GROUP BY LOWER(quotation_code)
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Case-insensitive duplicate values found in quotations.quotation_code; no schema changes were applied.';
    END IF;
END;
$$;

-- Drop only the former automatically named UNIQUE constraints on these exact
-- tables. Primary keys, foreign keys, and unrelated indexes are untouched.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.users'::regclass
          AND conname = 'users_email_key'
          AND contype = 'u'
    ) THEN
        ALTER TABLE public.users DROP CONSTRAINT users_email_key;
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.species'::regclass
          AND conname = 'species_name_key'
          AND contype = 'u'
    ) THEN
        ALTER TABLE public.species DROP CONSTRAINT species_name_key;
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.tanks'::regclass
          AND conname = 'tanks_code_key'
          AND contype = 'u'
    ) THEN
        ALTER TABLE public.tanks DROP CONSTRAINT tanks_code_key;
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.batches'::regclass
          AND conname = 'batches_batch_code_key'
          AND contype = 'u'
    ) THEN
        ALTER TABLE public.batches DROP CONSTRAINT batches_batch_code_key;
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.enquiries'::regclass
          AND conname = 'enquiries_enquiry_code_key'
          AND contype = 'u'
    ) THEN
        ALTER TABLE public.enquiries DROP CONSTRAINT enquiries_enquiry_code_key;
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.quotations'::regclass
          AND conname = 'quotations_quotation_code_key'
          AND contype = 'u'
    ) THEN
        ALTER TABLE public.quotations DROP CONSTRAINT quotations_quotation_code_key;
    END IF;
END;
$$;

-- Validate same-named relations instead of relying on IF NOT EXISTS, which
-- would silently skip an index with the wrong table or definition.
DO $$
DECLARE
    expected RECORD;
    existing_oid OID;
    existing RECORD;
BEGIN
    FOR expected IN
        SELECT *
        FROM (VALUES
            ('ux_users_email_lower', 'users', 'email'),
            ('ux_species_name_lower', 'species', 'name'),
            ('ux_tanks_code_lower', 'tanks', 'code'),
            ('ux_batches_code_lower', 'batches', 'batch_code'),
            ('ux_enquiries_code_lower', 'enquiries', 'enquiry_code'),
            ('ux_quotations_code_lower', 'quotations', 'quotation_code')
        ) AS required(index_name, table_name, column_name)
    LOOP
        existing_oid := to_regclass(format('public.%I', expected.index_name));

        IF existing_oid IS NULL THEN
            EXECUTE format(
                'CREATE UNIQUE INDEX %I ON public.%I (LOWER(%I))',
                expected.index_name,
                expected.table_name,
                expected.column_name
            );
        ELSE
            SELECT
                idx.relkind,
                table_namespace.nspname AS table_schema,
                table_class.relname AS table_name,
                index_info.indisunique AS is_unique,
                index_info.indisvalid AS is_valid,
                index_info.indisready AS is_ready,
                index_info.indisprimary AS is_primary,
                index_info.indisexclusion AS is_exclusion,
                index_info.indnatts AS attribute_count,
                index_info.indnkeyatts AS key_count,
                index_info.indpred IS NULL AS is_not_partial,
                pg_get_indexdef(idx.oid, 1, true) AS key_definition
            INTO existing
            FROM pg_class AS idx
            LEFT JOIN pg_index AS index_info ON index_info.indexrelid = idx.oid
            LEFT JOIN pg_class AS table_class ON table_class.oid = index_info.indrelid
            LEFT JOIN pg_namespace AS table_namespace ON table_namespace.oid = table_class.relnamespace
            WHERE idx.oid = existing_oid;

            IF existing.relkind IS DISTINCT FROM 'i'
               OR existing.table_schema IS DISTINCT FROM 'public'
               OR existing.table_name IS DISTINCT FROM expected.table_name
               OR existing.is_unique IS DISTINCT FROM TRUE
               OR existing.is_valid IS DISTINCT FROM TRUE
               OR existing.is_ready IS DISTINCT FROM TRUE
               OR existing.is_primary IS DISTINCT FROM FALSE
               OR existing.is_exclusion IS DISTINCT FROM FALSE
               OR existing.attribute_count IS DISTINCT FROM 1
               OR existing.key_count IS DISTINCT FROM 1
               OR existing.is_not_partial IS DISTINCT FROM TRUE
               -- PostgreSQL may display the implicit varchar-to-text cast in
               -- pg_get_indexdef; both forms describe LOWER of this column.
               OR existing.key_definition IS NULL
               OR existing.key_definition NOT IN (
                    format('lower(%I)', expected.column_name),
                    format('lower((%I)::text)', expected.column_name)
               )
            THEN
                RAISE EXCEPTION
                    'Existing relation public.% is not the expected valid UNIQUE index on public.%(LOWER(%)).',
                    expected.index_name,
                    expected.table_name,
                    expected.column_name;
            END IF;
        END IF;
    END LOOP;
END;
$$;

COMMIT;
