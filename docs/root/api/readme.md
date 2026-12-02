# API Reference

This section contains comprehensive API documentation for the Open Resource Broker.

## REST API Documentation

The plugin provides a REST API interface for all operations. The API follows OpenAPI 3.0 specification.

### Base URL
```
http://localhost:8000/api/v1
```

### Authentication
The API supports multiple authentication methods:
- JWT tokens
- AWS IAM authentication
- Amazon Cognito integration

### Endpoints

#### Templates
- `GET /templates` - List available templates
- `GET /templates/{id}` - Get template details
- `POST /templates/validate` - Validate template configuration

#### Machines
- `POST /machines` - Request machine provisioning
- `GET /machines/{id}` - Get machine details
- `DELETE /machines/{id}` - Terminate machine
- `GET /machines/{id}/history` - Recorded status changes of a machine, oldest first, with time and reason. Empty when nothing was recorded; 404 for an unknown machine.

#### Requests
- `GET /requests` - List provisioning requests. Optional `start_time` and `end_time` query parameters keep only requests created within the range (inclusive, ISO-8601; no offset means UTC, a date-only value is midnight UTC). A malformed value or a start after the end returns 400, and they cannot be combined with `sync=true`.
- `GET /requests/{id}` - Get request status
- `GET /requests/{id}/timeline` - Lifecycle events of a request, oldest first. Recorded events are used when there are any, otherwise the timeline is built from the request timestamps.
- `POST /requests/{id}/cancel` - Cancel request
- `POST /requests/{id}/confirm-terminated` - Confirm return-request machines are terminated (operator role)

### Response Format
All API responses follow a consistent format:

```json
{
  "success": true,
  "data": {},
  "error": null,
  "timestamp": "2025-07-09T07:00:00Z"
}
```

## Related Documentation
- [Developer Guide](../developer_guide/architecture.md) - Implementation guidance
- [User Guide](../user_guide/configuration.md) - Configuration options
