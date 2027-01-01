variable "project_name" {
  description = "Base name for AKS RAG resources"
  type        = string
  default     = "rag-aks"
}

variable "location" {
  description = "Azure region"
  type        = string
  default     = "South India"
}

variable "aks_node_count" {
  description = "Number of worker nodes in AKS default pool"
  type        = number
  default     = 1
}

variable "aks_vm_size" {
  description = "Cost-effective VM size for AKS worker node"
  type        = string
  default     = "Standard_D2als_v6"
}