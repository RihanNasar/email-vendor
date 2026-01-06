-- Add attachment fields to email_responses table
ALTER TABLE email_responses ADD COLUMN IF NOT EXISTS attachment_count INTEGER DEFAULT 0;
ALTER TABLE email_responses ADD COLUMN IF NOT EXISTS attachment_info JSON;

-- Add comment for documentation
COMMENT ON COLUMN email_responses.attachment_count IS 'Number of attachments included in the reply';
COMMENT ON COLUMN email_responses.attachment_info IS 'JSON metadata about attachments: {files: [{filename, size, content_type}]}';
