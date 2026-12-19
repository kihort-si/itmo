FROM joweisberg/phpvirtualbox@sha256:19ff001afc8f517e989c66bc3f02266829a27a7ff9b043d81e2d7f9d83e1c3f4
COPY patch-arm.php /tmp/lab3-patch-arm.php
RUN php84 /tmp/lab3-patch-arm.php \
    && php84 -l /var/www/endpoints/lib/vboxconnector.php \
    && rm /tmp/lab3-patch-arm.php
