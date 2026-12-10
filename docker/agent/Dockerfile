FROM ubuntu:24.04 AS faketime
RUN apt-get update && apt-get install -y --no-install-recommends build-essential git ca-certificates \
 && git clone --depth 1 https://github.com/wolfcw/libfaketime /src \
 && make -C /src/src libfaketime.so.1

FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-numpy python3-pandas python3-scipy python3-matplotlib python3-statsmodels \
      bc jq less procps \
 && rm -rf /var/lib/apt/lists/* /var/log/dpkg.log /var/log/apt /var/log/alternatives.log
COPY --from=faketime /src/src/libfaketime.so.1 /usr/lib/x86_64-linux-gnu/libtz.so.1
RUN echo /usr/lib/x86_64-linux-gnu/libtz.so.1 > /etc/ld.so.preload \
 && groupadd -g 976 trader && useradd -m -u 976 -g 976 -s /bin/bash trader
ENV FAKETIME_DONT_RESET=1 FAKETIME_DISABLE_SHM=1 FAKE_UTIME=1 TZ=UTC
USER trader
WORKDIR /work
