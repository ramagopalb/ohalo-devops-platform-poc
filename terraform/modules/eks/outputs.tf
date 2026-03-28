output "cluster_id" {
  description = "EKS cluster ID"
  value       = aws_eks_cluster.main.id
}

output "cluster_name" {
  description = "EKS cluster name"
  value       = aws_eks_cluster.main.name
}

output "cluster_endpoint" {
  description = "EKS cluster API endpoint"
  value       = aws_eks_cluster.main.endpoint
}

output "cluster_certificate_authority_data" {
  description = "Base64 encoded certificate data for the cluster"
  value       = aws_eks_cluster.main.certificate_authority[0].data
}

output "cluster_oidc_issuer_url" {
  description = "OIDC issuer URL for IRSA"
  value       = aws_eks_cluster.main.identity[0].oidc[0].issuer
}

output "oidc_provider_arn" {
  description = "ARN of the OIDC provider"
  value       = aws_iam_openid_connect_provider.eks.arn
}

output "node_security_group_id" {
  description = "Security group ID for worker nodes"
  value       = aws_security_group.eks_nodes.id
}

output "node_iam_role_arn" {
  description = "IAM role ARN for worker nodes"
  value       = aws_iam_role.eks_node.arn
}

output "on_demand_node_group_name" {
  description = "Name of the on-demand node group"
  value       = aws_eks_node_group.on_demand.node_group_name
}

output "spot_node_group_name" {
  description = "Name of the spot node group"
  value       = aws_eks_node_group.spot.node_group_name
}
