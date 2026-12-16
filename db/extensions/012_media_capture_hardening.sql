-- Task 12: offline capture identity, revision ordering, and safe public media.
ALTER TABLE lb.media
  ADD COLUMN IF NOT EXISTS capture_id uuid DEFAULT gen_random_uuid(),
  ADD COLUMN IF NOT EXISTS capture_revision integer NOT NULL DEFAULT 1;

UPDATE lb.media SET capture_id = gen_random_uuid() WHERE capture_id IS NULL;
ALTER TABLE lb.media ALTER COLUMN capture_id SET NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_media_listing_capture
  ON lb.media (listing_id, capture_id);

CREATE OR REPLACE FUNCTION lb.guard_media_capture_revision()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.shot_type_code IS NOT NULL AND EXISTS (
    SELECT 1 FROM lb.media m
    WHERE m.listing_id = NEW.listing_id
      AND m.shot_type_code = NEW.shot_type_code
      AND m.capture_revision > NEW.capture_revision
      AND m.status <> 'rejected'
  ) THEN
    RAISE EXCEPTION 'capture revision is older than the latest approved capture' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS media_capture_revision_guard ON lb.media;
CREATE TRIGGER media_capture_revision_guard
  BEFORE INSERT ON lb.media
  FOR EACH ROW EXECUTE FUNCTION lb.guard_media_capture_revision();

GRANT EXECUTE ON FUNCTION lb.guard_media_capture_revision() TO leakeybid_app, leakeybid_backoffice;
