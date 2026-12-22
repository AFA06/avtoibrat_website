from django.urls import path
from .views import *
from .leaderboard_views import student_leaderboard
from .task_views import student_tasks, student_task_detail, start_task_item
from .marathon_views import marathon_page, marathon_sections, start_marathon
from .journey_views import journey_page, journey_result
from .cheatsheet_views import cheatsheet_page
from .lecture_views import lecture_library, lecture_reader
from .numeric_views import numeric_page, start_numeric_mistakes, start_numeric_test
from .news_views import news_list, news_detail, notification_feed, notification_read


urlpatterns = [
    # ===== ASOSIY SAHIFALAR =====
    path('', index, name="home"),
    path('error/', error, name="error"),
    path('contact/', contact, name="contact"),
    path('faq/', faq, name="faq"),
    path('team/', team, name="team"),

    # ===== AUTH / DASHBOARD =====
    path('login/', login_view, name="login"),
    path('change-temporary-password/', change_temporary_password, name="change_temporary_password"),
    path('forgot-login/', forgot_login, name="forgot_login"),
    path('foydalanish-shartlari/', terms, name="terms"),
    path('yoriqnoma/', guide, name="guide"),
    path('logout/', user_logout, name="logout"),
    path('profile/', profile, name="profile"),
    path('dashboard/', dashboard, name="dashboard"),
    path('dashboard/clear-topics/', clear_dashboard_topics, name="clear_dashboard_topics"),
    path('yangiliklar/', news_list, name="news"),
    path('yangiliklar/<int:pk>/', news_detail, name="news_detail"),
    path('bildirishnomalar/', notification_feed, name="notifications"),
    path('bildirishnomalar/oqildi/', notification_read, name="notifications_read"),
    path('imtihonga-yol/', journey_page, name="journey"),
    path('imtihonga-yol/natija/<int:session_id>/', journey_result, name="journey_result"),
    path('leaderboard/', student_leaderboard, name="leaderboard"),
    path('vazifalar/', student_tasks, name="tasks"),
    path('vazifalar/<int:pk>/', student_task_detail, name="task_detail"),
    path('vazifalar/<int:pk>/start/<int:item_id>/', start_task_item, name="start_task_item"),
    path('marafon/', marathon_page, name="marathon"),
    path('marafon/start/', start_marathon, name="start_marathon"),
    path('marafon/clear-statistics/', clear_marathon_statistics, name="clear_marathon_statistics"),
    path('marafon/<int:size>/', marathon_sections, name="marathon_sections"),
    path('marafon/<int:size>/clear-statistics/', clear_marathon_statistics, name="clear_marathon_statistics"),
    path('contact_list/', contact_list, name="contact_list"),
    path('shpargalka/', cheatsheet_page, name="cheatsheet"),
    path('konspekt/', lecture_library, name='lecture_library'),
    path('konspekt/<slug:slug>/', lecture_reader, name='lecture_reader'),
    path('manular/', manular, name="manular"),
    path('manular/<int:pk>/korish/', manular_view, name="manular_view"),


    path('mavzulashtirilgan/', mavzulashtirilgan, name="mavzulashtirilgan"),
    path('mavzulashtirilgan/clear-statistics/', clear_topic_statistics, name="clear_topic_statistics"),
    path('ohshash_savollar/', ohshash_savollar, name="ohshash_savollar"),
    path('raqamli/', numeric_page, name="raqamli_testlar"),
    path('raqamli/start/<int:part>/', start_numeric_test, name="start_raqamli_test"),
    path('raqamli/xatolar/<int:part>/', start_numeric_mistakes, name="start_raqamli_mistakes"),

    path(
            'mavzu/start/<int:topic_id>/',
            start_mavzu_test,
            name='start_mavzu_test'
        ),
    path(
        'ohshash/start/<int:group_id>/',
        start_ohshash_test,
        name='start_ohshash_test'
    ),


    path('saqlangan/', saqlangan, name="saqlangan"),
    path('saqlangan/clear/', clear_saved_questions, name="clear_saved_questions"),
    path('saqlangan/start/', start_saqlangan_test, name="start_saqlangan_test"),
    path(
        "toggle-save-question/",
        toggle_save_question,
        name="toggle_save_question"
    ),
    path(
        "delete-saved-question/",
        delete_saved_question,
        name="delete_saved_question"
    ),


    path('result/', result, name="result"),

    # ===== SHABLON TEST =====
    path("clear-statistics/", clear_statistics, name="clear_statistics"),
    path("clear-real-statistics/", clear_real_statistics, name="clear_real_statistics"),


    path(
        'shablon-test/',
        shablon_test,
        name='shablon_test'
    ),
    path(
        'shablon-test/start/<int:category_id>/',
        start_shablon_test,
        name='start_shablon_test'
    ),
    # ===== REAL / SINOV TEST =====
    path(
        'real_imtihon/',
        real_imtihon,
        name="real_imtihon"
    ),
    path('real_imtihon/start/<int:size>/', start_real_exam, name="start_real_exam"),
    path('test-session/<int:session_id>/pause/', pause_test, name="pause_test"),
    path(
        'test-session/<int:session_id>/',
        test_page,            # test oynasi
        name="test_page"
    ),
    path(
        'test-finish/<int:session_id>/',
        finish_test,
        name="finish_test"
    ),
    path(
        'test-result/<int:session_id>/',
        test_result,
        name="test_result"
    ),
    path('savol-izoh/<int:question_id>/', question_explanation, name="question_explanation"),
    path(
        'submit-answer/',
        submit_answer,
        name="submit_answer"
    ),

    # ===== YO‘L BELGILARI =====
    path('road_signs/', road_signs, name='road_signs'),
    path(
        'road_signs/<slug:category_slug>/',
        road_signs_two,
        name='road_signs_two'
    ),
]
