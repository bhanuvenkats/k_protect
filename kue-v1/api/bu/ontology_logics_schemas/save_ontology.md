currently i'm getting the response like :

{
  "schemas": [
    {
      "schema_name": "kue",
      "description": "lllllllllllll",
      "is_new": true,
      "is_deleted": false,
      "tables": [
        {
          "table_name": "example_table1",
          "description": "",
          "is_new": true,
          "is_deleted": false,
          "columns": [
            {
              "column_name": "id",
              "data_type": "integer",
              "description": "",
              "is_new": true,
              "is_deleted": false
            },
            {
              "column_name": "name",
              "data_type": "character varying",
              "description": "",
              "is_new": true,
              "is_deleted": false
            },
            {
              "column_name": "created_at",
              "data_type": "timestamp without time zone",
              "description": "",
              "is_new": true,
              "is_deleted": false
            },
            {
              "column_name": "is_active",
              "data_type": "boolean",
              "description": "",
              "is_new": true,
              "is_deleted": false
            },
            {
              "column_name": "app_code",
              "data_type": "character varying",
              "description": "",
              "is_new": true,
              "is_deleted": false
            },
            {
              "column_name": "data_source_code",
              "data_type": "character varying",
              "description": "",
              "is_new": true,
              "is_deleted": false
            }
          ],
          "keys": {
            "primary_key": {
              "is_new": true,
              "is_deleted": false,
              "description": "",
              "columns": [
                "id"
              ]
            },
            "unique_constraints": [],
            "foreign_keys": [
              {
                "is_new": true,
                "is_deleted": false,
                "description": "",
                "column": "app_code",
                "foreign_table_schema": "kue",
                "foreign_table_name": "t_ap_application",
                "foreign_column_name": "app_code"
              },
              {
                "is_new": true,
                "is_deleted": false,
                "description": "",
                "column": "data_source_code",
                "foreign_table_schema": "kue",
                "foreign_table_name": "t_db_data_source",
                "foreign_column_name": "data_source_code"
              }
            ],
            "indexes": [
              {
                "is_new": true,
                "is_deleted": false,
                "description": "",
                "index_name": "example_table1_pkey",
                "columns": [
                  "id"
                ]
              }
            ]
          }
        }
      ]
    }
  ]
}

and i will store the data into table :

-- kue.t_data_source_ontology definition

-- Drop table

-- DROP TABLE kue.t_data_source_ontology;

CREATE TABLE kue.t_data_source_ontology (
	id int4 DEFAULT nextval('kue.t__data_source_analogy_schema_id_seq'::regclass) NOT NULL,
	data_source_code varchar(64) NOT NULL,
	schema_name varchar(128) NOT NULL,
	"tables" jsonb NOT NULL,
	created_at timestamp DEFAULT CURRENT_TIMESTAMP NULL,
	schema_description varchar(256) NULL,
	CONSTRAINT t__data_source_analogy_schema_pkey PRIMARY KEY (id),
	CONSTRAINT t__data_source_ontology_unique_code_schema UNIQUE (data_source_code, schema_name)
);


-- kue.t_data_source_ontology foreign keys

ALTER TABLE kue.t_data_source_ontology ADD CONSTRAINT t__data_source_ontology_data_source_code_fkey FOREIGN KEY (data_source_code) REFERENCES kue.t_db_data_source(data_source_code) ON DELETE CASCADE;

and where i will store data into it like :

129	2FMNYK	kue	{"keys": {"indexes": [{"columns": ["id"], "index_name": "example_table1_pkey", "description": ""}], "primary_key": {"columns": ["id"], "description": ""}, "foreign_keys": [{"column": "app_code", "description": "", "foreign_table_name": "t_ap_application", "foreign_column_name": "app_code", "foreign_table_schema": "kue"}, {"column": "data_source_code", "description": "", "foreign_table_name": "t_db_data_source", "foreign_column_name": "data_source_code", "foreign_table_schema": "kue"}], "unique_constraints": [{"columns": ["name"], "description": ""}]}, "columns": [{"data_type": "integer", "column_name": "id", "description": ""}, {"data_type": "character varying", "column_name": "name", "description": ""}, {"data_type": "timestamp without time zone", "column_name": "created_at", "description": ""}, {"data_type": "boolean", "column_name": "is_active", "description": ""}, {"data_type": "character varying", "column_name": "app_code", "description": ""}, {"data_type": "character varying", "column_name": "data_source_code", "description": ""}], "table_name": "example_table1", "description": ""}	2025-10-16 17:14:20.096	lllllllllllll


where my schema name got parsed and stored into schema_name and the description got parsed and will stored into schema_description