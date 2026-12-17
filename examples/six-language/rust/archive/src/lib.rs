use actix_web::get;

#[get("/archive/{id}")]
pub async fn archive() -> &'static str {
    "archived"
}
