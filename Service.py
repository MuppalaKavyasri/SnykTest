#! /usr/bin/python3.6
import os.path
import time

import yaml
from flask import Flask
from flask_cors import CORS
from flask import jsonify
from apscheduler.schedulers.background import BackgroundScheduler
from pytz import timezone
import Config
import DmapInitializer
from Utils import Analytics, Postgres
from controllers import about_controller, analytics_controller, app_migration_controller, assessment_quote_controller, \
    azure_controller, data_migration_controller, data_migration_kit_controller, data_validation_controller, \
    data_validation_kit_controller, db_app_intake_controller, db_assessment_controller, db_discovery_controller, \
    db_setup_controller, functional_validation_controller, genai_controller, general_controller, license_controller, \
    logical_validation_controller, master_worker_controller, schema_conversion_controller, user_controller, \
    utils_controller, db_pre_assessment_controller, db_desktop_controller

app = Flask(__name__)

cors_api = CORS(app, resources={r"/api/*": {"origins": "*"}})
cors_app_api = CORS(app, resources={r"/appapi/*": {"origins": "*"}})

bg_scheduler = BackgroundScheduler(daemon=True, timezone=timezone("Asia/Kolkata"))
bg_scheduler.start()


@app.errorhandler(Exception)
def handle_exception(error):
    logger = Config.ConfigCls().get_logger('Main Service')
    logger.error(error,extra={"data": ''})
    return jsonify(
        {'status': 'Failed',
         'message': 'An unexpected error occurred while processing your request. Please try again later. '
                    'For more details, check the server logs.'}
    ), 500


app.register_blueprint(about_controller.about_bp, url_prefix='/api')
app.register_blueprint(analytics_controller.analytics_bp, url_prefix='/api')
app.register_blueprint(app_migration_controller.app_migration_bp)
app.register_blueprint(assessment_quote_controller.assessment_quote_bp, url_prefix='/api')
app.register_blueprint(azure_controller.azure_bp, url_prefix='/api')
app.register_blueprint(data_migration_controller.data_migration_bp, url_prefix='/api')
app.register_blueprint(data_migration_kit_controller.data_migration_kit_bp, url_prefix='/api')
app.register_blueprint(data_validation_controller.data_validation_bp, url_prefix='/api')
app.register_blueprint(data_validation_kit_controller.data_validation_kit_bp, url_prefix='/api')
app.register_blueprint(db_app_intake_controller.db_app_intake_bp, url_prefix='/api')
app.register_blueprint(db_assessment_controller.db_assessment_bp, url_prefix='/api')
app.register_blueprint(db_discovery_controller.db_discovery_bp, url_prefix='/api')
app.register_blueprint(db_setup_controller.db_setup_bp, url_prefix='/api')
app.register_blueprint(functional_validation_controller.functional_validation_bp, url_prefix='/api')
app.register_blueprint(genai_controller.genai_bp, url_prefix='/api')
app.register_blueprint(general_controller.general_bp, url_prefix='/api')
app.register_blueprint(license_controller.license_bp, url_prefix='/api')
app.register_blueprint(logical_validation_controller.logical_validation_bp, url_prefix='/api')
app.register_blueprint(master_worker_controller.master_worker_bp(bg_scheduler), url_prefix='/api')
app.register_blueprint(schema_conversion_controller.schema_conversion_bp, url_prefix='/api')
app.register_blueprint(user_controller.user_bp, url_prefix='/api')
app.register_blueprint(utils_controller.utils_bp(bg_scheduler), url_prefix='/api')
app.register_blueprint(db_pre_assessment_controller.db_pre_assessment_bp, url_prefix='/api')
app.register_blueprint(db_desktop_controller.db_desktop_bp, url_prefix='/api')

if __name__ == '__main__':
    yaml_file_path = Config.ConfigCls().get_token('Environment', 'DbConfig.path')
    yaml_file_name = Config.ConfigCls().get_token('Environment', 'DbConfig.file')
    yaml_path = Config.ConfigCls().get_token('Environment', 'DbConfig.file_path')
    service_host = Config.ConfigCls().get_token('Environment', 'service.host')
    service_port = Config.ConfigCls().get_token('Environment', 'service.port')

    if not os.path.exists(yaml_path):
        Config.ConfigCls().create_yaml_file(yaml_file_path, yaml_file_name)
    if os.path.isfile(os.path.join(yaml_file_path, yaml_file_name)):
        with open(os.path.join(yaml_file_path, yaml_file_name), "r") as file:
            yaml_data = yaml.safe_load(file)
            node_type = yaml_data['node_type']
    else:
        node_type = 'analytics_master'

    if node_type == 'analytics_master' or node_type == '' or node_type is None:
        DmapInitializer.DmapInitializer().process(bg_scheduler=bg_scheduler)
        app.run(host=service_host, port=service_port)
    else:
        service_started = False
        connection_established = False
        while True:
            try:
                db_obj = Postgres.PostgresCls()
                db_obj.db_connect()
                DmapInitializer.DmapInitializer().process(bg_scheduler=bg_scheduler)
                connection_established = True
                break
            except Exception as e:
                if not service_started:
                    service_started = True
                    app.run(host=service_host, port=service_port)
                time.sleep(60)

        if connection_established:
            app.run(host=service_host, port=service_port)
