output "engine_id" {
  value       = google_discovery_engine_search_engine.app.engine_id
  description = "The engine identifier"
}

output "engine_name" {
  value       = google_discovery_engine_search_engine.app.name
  description = "Full resource name of the search engine"
}

output "id" {
  value       = google_discovery_engine_search_engine.app.id
  description = "Full identifier: projects/{{project}}/locations/{{location}}/collections/{{collection}}/engines/{{engine_id}}"
}
