variable "TAG" {
  default = "0.1.0-alpha.1"
}

group "default" {
  targets = ["mockingbird"]
}

target "mockingbird" {
  context    = "."
  dockerfile = "Dockerfile"
  tags       = ["mockingbird:${TAG}", "mockingbird:latest"]
  platforms  = ["linux/amd64", "linux/arm64"]
}
