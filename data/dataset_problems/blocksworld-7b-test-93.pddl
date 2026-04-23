

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b6)
(ontable b2)
(ontable b3)
(on b4 b5)
(on b5 b3)
(on b6 b7)
(on b7 b4)
(clear b1)
(clear b2)
)

(:goal
(and
(on b2 b5)
(on b3 b7)
(on b4 b6)
(on b5 b1)
(on b7 b2))
)
)


