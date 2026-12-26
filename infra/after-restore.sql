-- Run on the newly restored Studio database before starting the app.
-- Restoring a backup must never restore consent or cached provider results.
BEGIN;
DO $$
BEGIN
    IF to_regclass('public.analytics_grants') IS NOT NULL THEN
        DELETE FROM public.analytics_runs;
        DELETE FROM public.analytics_observations;
        DELETE FROM public.analytics_grants;
        UPDATE public.publications SET status='pending', published_at=NULL, next_check=now();
    END IF;
END $$;
COMMIT;
