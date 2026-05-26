# Template System Documentation

## Overview

The template system consists of two types of templates:
1. **Prompt Templates** - Used to guide AI content generation
2. **Message Templates** - Finalized, channel-specific marketing messages

## Prompt Templates

Prompt templates define the structure for AI-generated content. They consist of:
- System prompt: Instructions for the AI
- User template: Template with variables for content generation
- Variables: Placeholders that will be filled with actual data

### Example Prompt Template
```json
{
  "name": "Welcome Email",
  "system_prompt": "You are a helpful marketing assistant...",
  "user_template": "Welcome {{name}}! We're excited to have you...",
  "variables": ["name", "company"]
}
```

## Message Templates

Message templates are the final, polished versions of marketing messages for specific channels.

### Example Message Template
```json
{
  "name": "Welcome Email - Final",
  "channel": "email",
  "subject": "Welcome to Our Service!",
  "body": "Dear {{name}},\n\nWe're thrilled to welcome you..."
}
```

## Campaign Steps

Campaigns can now be configured with multiple steps, each using a dedicated template. This allows for creating complex email sequences.

### Campaign Structure
```json
{
  "name": "Welcome Sequence",
  "steps": [
    {
      "step_number": 1,
      "template_id": 1,
      "delay_days": 0
    },
    {
      "step_number": 2,
      "template_id": 2,
      "delay_days": 3
    }
  ]
}
```

## Sequence Enrollment System

For detailed information about how the sequence enrollment system works, see [Sequence Enrollment Documentation](./sequence_enrollment.md).

The system follows industry best practices used by major SaaS platforms:
- Each lead has an explicit enrollment record tracking their current step
- No runtime calculations - state is stored in the database
- Efficient automation engine that simply executes what the enrollment says
- Scalable architecture supporting thousands of concurrent sequences

## API Endpoints

### Templates
- `GET /api/v1/templates/` - List all templates
- `POST /api/v1/templates/` - Create a new template
- `GET /api/v1/templates/{id}` - Get a specific template
- `PUT /api/v1/templates/{id}` - Update a template
- `DELETE /api/v1/templates/{id}` - Delete a template

### Prompt Templates
- `GET /api/v1/prompt-templates/` - List all prompt templates
- `POST /api/v1/prompt-templates/` - Create a new prompt template
- `GET /api/v1/prompt-templates/{id}` - Get a specific prompt template
- `PUT /api/v1/prompt-templates/{id}` - Update a prompt template
- `DELETE /api/v1/prompt-templates/{id}` - Delete a prompt template

### Campaigns
- `GET /api/v1/campaigns/` - List all campaigns
- `POST /api/v1/campaigns/` - Create a new campaign with steps
- `GET /api/v1/campaigns/{id}` - Get a specific campaign
- `PUT /api/v1/campaigns/{id}` - Update a campaign and its steps
- `DELETE /api/v1/campaigns/{id}` - Delete a campaign

### Sequence Enrollments
- `GET /api/v1/sequence-enrollments/` - List all sequence enrollments
- `POST /api/v1/sequence-enrollments/` - Create a new sequence enrollment
- `GET /api/v1/sequence-enrollments/{id}` - Get a specific sequence enrollment
- `PUT /api/v1/sequence-enrollments/{id}` - Update a sequence enrollment
- `DELETE /api/v1/sequence-enrollments/{id}` - Delete a sequence enrollment

## AI Content Generation

The system can generate content using AI based on prompt templates:

```javascript
const request = {
  template_id: 1,
  variables: {
    name: "John Doe",
    company: "Acme Corp"
  },
  llm_tier: "production" // or "dev" for development
};

const response = await generateAIContent(request);
```

## Best Practices

1. **Separate Concerns**: Use prompt templates for AI generation and message templates for final content
2. **Variable Consistency**: Ensure variables in prompt templates match those used in message templates
3. **Template Reusability**: Design templates to be reusable across different campaigns
4. **Campaign Sequences**: Use the step-based campaign system for complex email sequences
5. **Multi-tenancy**: All templates and campaigns are scoped to tenants for proper isolation