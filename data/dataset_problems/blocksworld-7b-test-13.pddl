

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b7)
(on b2 b4)
(on b3 b6)
(on b4 b5)
(on b5 b3)
(on b6 b1)
(ontable b7)
(clear b2)
)

(:goal
(and
(on b2 b5)
(on b4 b7)
(on b6 b4)
(on b7 b1))
)
)


