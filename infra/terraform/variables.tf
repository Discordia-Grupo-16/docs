variable "aws_region" {
  type        = string
  default     = "us-east-1"
  description = "Región de AWS donde se despliega Discordia"
}

variable "project_name" {
  type        = string
  default     = "discordia"
  description = "Nombre base para los recursos"
}

variable "cloudinary_cloud_name" {
  type        = string
  description = "Cloudinary cloud name compartido por community y chat (SCRUM-48). Usado por chat para validar que las URLs de adjuntos vengan de Cloudinary."
}
