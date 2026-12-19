export interface ArticleCitation {
  article_number: string
  article_label: string
  source_title: string
  pages: number[]
}

export interface ChatResponse {
  status: 'answered' | 'refused' | 'insufficient_evidence'
  answer: string
  articles: ArticleCitation[]
  request_id: string
  index_version?: string | null
}

export interface SourceInfo {
  source_title: string
  source_version: string | null
  source_file_name: string | null
  ingestion_date: string | null
  index_version: string
  articles_indexed: number
}
