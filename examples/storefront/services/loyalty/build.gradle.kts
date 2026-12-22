plugins {
    kotlin("jvm") version "2.3.0"
    kotlin("plugin.spring") version "2.3.0"
}

dependencies {
    implementation("org.springframework.kafka:spring-kafka:3.3.0")
}
